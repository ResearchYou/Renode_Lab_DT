/* MedPanel design B: the edge interrupt owns the encoder and the push key (edge lockout);
 * the main loop only renders, every 20 ms, and writes the changed columns.
 */
#include <zephyr/kernel.h>
#include <string.h>

#include <medpanel.h>
#include <mp_pure.h>

#define LOCKOUT_US 50000u
#define RENDER_US 20000

static volatile int rate = 60;
static volatile int step = 1;
static uint8_t prev_ab;
static uint8_t push_state;
static uint32_t push_since;

/* interrupt context, or the main loop with interrupts locked */
static void on_input(void)
{
	uint8_t in = mp_input_read();
	uint8_t push = (in >> 4) & 1u;
	uint32_t now = mp_now_us();
	int delta = mp_decode_step(prev_ab, in & 3u);

	prev_ab = in & 3u;
	rate = CLAMP(rate + delta * step, 10, 250);

	/* take a key change at once, then ignore its bounce */
	if (push != push_state && now - push_since >= LOCKOUT_US) {
		push_state = push;
		push_since = now;
		if (push) {
			step = step == 1 ? 10 : 1;
		}
	}
}

static void put_number(char *at, int width, int value)
{
	for (int i = width - 1; i >= 0; i--) {
		at[i] = (value || i == width - 1) ? (char)('0' + value % 10) : ' ';
		value /= 10;
	}
}

static void show(uint8_t row, char shown[MP_COLUMNS], const char line[MP_COLUMNS])
{
	int first = 0, last = MP_COLUMNS - 1;

	while (first < MP_COLUMNS && line[first] == shown[first]) {
		first++;
	}
	if (first == MP_COLUMNS) {
		return;
	}
	while (line[last] == shown[last]) {
		last--;
	}
	memcpy(shown + first, line + first, last - first + 1);
	mp_display_write(row, (uint8_t)first, line + first, (uint8_t)(last - first + 1));
}

void mp_app(void)
{
	static const char alarm_line[5][MP_COLUMNS + 1] = {
		"ALARM H OCCLUSION       ", "ALARM H AIR             ",
		"ALARM M RESERVOIR       ", "ALARM L BATTERY         ",
		"ALARM NONE              ",
	};
	char shown[2][MP_COLUMNS];
	char row0[MP_COLUMNS + 1];

	memset(shown, 0, sizeof(shown));
	prev_ab = mp_input_read() & 3u;
	mp_on_input(on_input);

	while (1) {
		struct mp_pump pump;
		bool active[4];
		unsigned int key = irq_lock();

		on_input(); /* catch a key change that fell inside a lockout */
		int now_rate = rate;
		int now_step = step;

		irq_unlock(key);

		mp_pump_read(&pump);
		for (uint8_t i = 0; i < 4; i++) {
			active[i] = mp_alarm_true(i, &pump);
		}
		memcpy(row0, "RATE=    FLOW=    S=    ", sizeof(row0));
		put_number(row0 + 5, 3, now_rate);
		put_number(row0 + 14, 3, CLAMP(pump.flow_mlh, 0, 999));
		put_number(row0 + 20, 2, now_step);

		int8_t top = mp_priority(active);

		show(1, shown[1], alarm_line[top < 0 ? 4 : top]);
		show(0, shown[0], row0);
		mp_sleep_us(RENDER_US);
	}
}
