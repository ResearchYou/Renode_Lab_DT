/* MedPanel measurement probes (step 1, second half). Laid over the smoke firmware by
 * run_cluster.sh (src "probe"). One build per -D selector; each probe prints its raw times on
 * the console (the console is not graded) and leaves the plant to write panel.log.
 */
#include <stdint.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include <medpanel.h>

#define N_EDGES 200

static void stay_alive(void)
{
	for (;;) {
		mp_sleep_us(100000);
	}
}

#if defined(PROBE_M1_IRQ)
static volatile uint32_t m1_t[N_EDGES];
static volatile uint8_t m1_v[N_EDGES];
static volatile int m1_n;

static void m1_edge(void)
{
	int32_t now = (int32_t)mp_now_us();
	uint8_t raw = mp_input_read();
	unsigned int key = irq_lock();

	if (m1_n < N_EDGES) {
		m1_t[m1_n] = (uint32_t)now;
		m1_v[m1_n] = raw;
		m1_n++;
	}
	irq_unlock(key);
}

void mp_app(void)
{
	mp_on_input(m1_edge);
	while (m1_n < N_EDGES) {
		mp_sleep_us(1000);
	}
	printk("M1 irq n=%d\n", m1_n);
	for (int i = 0; i < m1_n; i++) {
		printk("M1I %d %u %u\n", i, m1_t[i], m1_v[i]);
	}
	printk("M1IEND\n");
	stay_alive();
}
#elif defined(PROBE_M1_POLL)
void mp_app(void)
{
	uint32_t m1_t[N_EDGES];
	uint8_t m1_v[N_EDGES];
	int n = 0;
	uint8_t last = mp_input_read() & 0x1fu;

	for (;;) {
		mp_sleep_us(10000);
		uint8_t raw = mp_input_read() & 0x1fu;

		if (raw != last) {
			last = raw;
			if (n < N_EDGES) {
				m1_t[n] = mp_now_us();
				m1_v[n] = raw;
				n++;
			}
			if (n >= N_EDGES) {
				break;
			}
		}
	}
	printk("M1 poll n=%d\n", n);
	for (int i = 0; i < n; i++) {
		printk("M1P %d %u %u\n", i, m1_t[i], m1_v[i]);
	}
	printk("M1PEND\n");
	stay_alive();
}
#elif defined(PROBE_M2)
void mp_app(void)
{
	uint32_t tb[52], ta[52];
	char row0[24] = "0123456789abcdefghijklmn";
	char row1[24] = "ABCDEFGHIJKLMNOPQRSTUVWX";
	int idx = 0;

	for (int w = 0; w < 52; w++) {
		uint8_t row;
		uint8_t col;
		char text[3];
		uint8_t n;

		if (w == 0) {
			row = 0; col = 0; n = 24;
		} else if (w == 1) {
			row = 1; col = 0; n = 24;
		} else {
			row = (uint8_t)(w & 1);
			col = (uint8_t)(w % 20);
			n = 2;
			text[0] = (char)('A' + (w % 26));
			text[1] = (char)('0' + (w % 10));
			text[2] = '\0';
		}
		tb[idx] = mp_now_us();
		if (n == 24) {
			mp_display_write(row, col, w == 0 ? row0 : row1, 24);
		} else {
			mp_display_write(row, col, text, 2);
		}
		ta[idx] = mp_now_us();
		idx++;
	}
	printk("M2 n=%d\n", idx);
	for (int i = 0; i < idx; i++) {
		printk("M2W %d %u %u\n", i, tb[i], ta[i]);
	}
	printk("M2END\n");
	stay_alive();
}
#elif defined(PROBE_M3_CALLS)
void mp_app(void)
{
	struct mp_pump p;
	uint32_t t0 = mp_now_us();

	for (int i = 0; i < 1000; i++) {
		mp_pump_read(&p);
	}
	uint32_t t1 = mp_now_us();

	printk("M3CALLS n=1000 t0=%u t1=%u total=%u\n", t0, t1, t1 - t0);
	stay_alive();
}
#elif defined(PROBE_M3_READ10) || defined(PROBE_M3_READ1)
void mp_app(void)
{
	struct mp_pump p;
#if defined(PROBE_M3_READ10)
	const uint32_t interval = 10000;
	const char *name = "read10";
#else
	const uint32_t interval = 1000;
	const char *name = "read1";
#endif
	int32_t t0 = (int32_t)mp_now_us();
	int32_t until = t0 + 20000000;
	uint32_t n = 0;

	while ((int32_t)((int32_t)mp_now_us() - until) < 0) {
		mp_pump_read(&p);
		n++;
		mp_sleep_us(interval);
	}
	printk("M3READ %s n=%u t0=%d t1=%d interval=%u\n", name, n, t0, (int32_t)mp_now_us(), interval);
	stay_alive();
}
#elif defined(PROBE_M3_READ10ABS) || defined(PROBE_M3_READ1ABS)
void mp_app(void)
{
	struct mp_pump p;
#if defined(PROBE_M3_READ10ABS)
	const uint32_t interval = 10000;
	const char *name = "read10abs";
#else
	const uint32_t interval = 1000;
	const char *name = "read1abs";
#endif
	int32_t t0 = (int32_t)mp_now_us();
	int32_t until = t0 + 20000000;
	int32_t next = t0 + (int32_t)interval;
	uint32_t n = 0;

	while ((int32_t)((int32_t)mp_now_us() - until) < 0) {
		mp_pump_read(&p);
		n++;
		int32_t now = (int32_t)mp_now_us();
		int32_t delta = next - now;

		mp_sleep_us(delta > 0 ? (uint32_t)delta : 1u);
		next += (int32_t)interval;
	}
	printk("M3READ %s n=%u t0=%d t1=%d interval=%u\n", name, n, t0, (int32_t)mp_now_us(), interval);
	stay_alive();
}
#elif defined(PROBE_M4)
void mp_app(void)
{
	uint32_t btb[50], bta[50], ltb[50], lta[50];

	for (int i = 0; i < 50; i++) {
		btb[i] = mp_now_us();
		mp_buzzer((i & 1) ? 0 : 1);
		bta[i] = mp_now_us();
		ltb[i] = mp_now_us();
		mp_lamp((i & 1) ? 0 : 1);
		lta[i] = mp_now_us();
		mp_sleep_us(100000);
	}
	printk("M4 n=50\n");
	for (int i = 0; i < 50; i++) {
		printk("M4T %d %u %u %u %u\n", i, btb[i], bta[i], ltb[i], lta[i]);
	}
	printk("M4END\n");
	stay_alive();
}
#elif defined(PROBE_M5_REL10000) || defined(PROBE_M5_REL9500) || \
      defined(PROBE_M5_REL9999) || defined(PROBE_M5_ABS)
void mp_app(void)
{
	uint32_t ts[200];
#if defined(PROBE_M5_REL10000)
	const uint32_t rel = 10000;
	const char *name = "REL10000";
#elif defined(PROBE_M5_REL9500)
	const uint32_t rel = 9500;
	const char *name = "REL9500";
#elif defined(PROBE_M5_REL9999)
	const uint32_t rel = 9999;
	const char *name = "REL9999";
#else
	const char *name = "ABS";
#endif
	uint32_t t0 = mp_now_us();

#if defined(PROBE_M5_ABS)
	int32_t next = (int32_t)t0 + 10000;

	for (int i = 0; i < 200; i++) {
		int32_t now = (int32_t)mp_now_us();
		int32_t delta = next - now;

		mp_sleep_us(delta > 0 ? (uint32_t)delta : 1u);
		ts[i] = mp_now_us();
		next += 10000;
	}
#else
	for (int i = 0; i < 200; i++) {
		mp_sleep_us(rel);
		ts[i] = mp_now_us();
	}
#endif
	printk("M5 variant=%s t0=%u n=200\n", name, t0);
	for (int i = 0; i < 200; i++) {
		printk("M5T %d %u\n", i, ts[i]);
	}
	printk("M5END\n");
	stay_alive();
}
#elif defined(PROBE_M6_SPIN)
void mp_app(void)
{
	volatile uint8_t sum = 0;

	for (;;) {
		sum = (uint8_t)(sum ^ mp_input_read());
	}
}
#else
#error "define one PROBE_* selector"
#endif
