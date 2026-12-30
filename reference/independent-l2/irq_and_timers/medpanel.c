/* MedPanel level 2, design B: inputs in the edge interrupt, alarms as bit masks in the main
 * loop, the buzzer pattern and the silence on kernel timers.
 */
#include <zephyr/kernel.h>
#include <string.h>

#include <medpanel.h>
#include <mp_pure.h>

#define LOCKOUT_US 50000u
#define QUALIFY_US 100000u
#define SILENCE_MS 2000
#define RENDER_US 10000

#define EV_SILENCE 0
#define EV_ACK 1

static volatile int rate = 60;
static volatile int step = 1;
static uint8_t prev_ab;
static uint8_t keys;
static uint32_t key_since[3];
static atomic_t events;

static const int16_t clear_at[4] = { 400, 40, 45, 25 };

static void buzzer_toggle(struct k_timer *t);
K_TIMER_DEFINE(buzzer_timer, buzzer_toggle, NULL);
K_TIMER_DEFINE(silence_timer, NULL, NULL);
static int buzzer_level;

static void buzzer_toggle(struct k_timer *t)
{
	ARG_UNUSED(t);
	buzzer_level = !buzzer_level;
	mp_buzzer(buzzer_level);
}

/* interrupt context, or the main loop with interrupts locked */
static void on_input(void)
{
	uint8_t in = mp_input_read();
	uint32_t now = mp_now_us();
	int delta = mp_decode_step(prev_ab, in & 3u);

	prev_ab = in & 3u;
	rate = CLAMP(rate + delta * step, 10, 250);

	for (int k = 0; k < 3; k++) {
		uint8_t level = (in >> (2 + k)) & 1u;

		if (level == ((keys >> k) & 1u) || now - key_since[k] < LOCKOUT_US) {
			continue;
		}
		keys ^= BIT(k);
		key_since[k] = now;
		if (!level) {
			continue;
		}
		if (k == 2) {
			step = step == 1 ? 10 : 1;
		} else {
			atomic_set_bit(&events, k);
		}
	}
}

/* period in ms of the pattern now running, 0 when quiet */
static void set_pattern(int half_ms)
{
	static int running;

	if (half_ms == running) {
		return;
	}
	running = half_ms;
	k_timer_stop(&buzzer_timer);
	buzzer_level = half_ms != 0;
	mp_buzzer(buzzer_level);
	if (half_ms) {
		k_timer_start(&buzzer_timer, K_MSEC(half_ms), K_MSEC(half_ms));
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
	if (memcmp(shown, line, MP_COLUMNS) != 0) {
		memcpy(shown, line, MP_COLUMNS);
		mp_display_write(row, 0, line, MP_COLUMNS);
	}
}

void mp_app(void)
{
	static const char alarm_line[5][MP_COLUMNS + 1] = {
		"ALARM H OCCLUSION       ", "ALARM H AIR             ",
		"ALARM M RESERVOIR       ", "ALARM L BATTERY         ",
		"ALARM NONE              ",
	};
	static const int half_ms[4] = { 100, 100, 250, 500 };
	char shown[2][MP_COLUMNS];
	char row0[MP_COLUMNS + 1];
	uint8_t active = 0, latched = 0, moving = 0;
	uint32_t since[4];

	memset(shown, 0, sizeof(shown));
	prev_ab = mp_input_read() & 3u;
	mp_on_input(on_input);

	while (1) {
		struct mp_pump pump;
		unsigned int key = irq_lock();

		on_input();
		int now_rate = rate;
		int now_step = step;

		irq_unlock(key);

		uint32_t now = mp_now_us();

		mp_pump_read(&pump);
		int16_t field[4] = { pump.pressure_mmhg, pump.air_ul, pump.reservoir_ml,
				     pump.battery_pct };

		for (int c = 0; c < 4; c++) {
			bool on = active & BIT(c);
			bool high = c < 2;
			bool out;

			if (on) {
				out = high ? field[c] <= clear_at[c] : field[c] >= clear_at[c];
			} else {
				out = mp_alarm_true(c, &pump);
			}
			if (!out) {
				moving &= ~BIT(c);
			} else if (!(moving & BIT(c))) {
				moving |= BIT(c);
				since[c] = now;
			} else if (now - since[c] >= QUALIFY_US) {
				moving &= ~BIT(c);
				active ^= BIT(c);
				latched |= active & BIT(c);
			}
		}
		if (atomic_test_and_clear_bit(&events, EV_ACK)) {
			latched = 0;
		}

		uint8_t shown_mask = active | latched;

		if (atomic_test_and_clear_bit(&events, EV_SILENCE) && shown_mask) {
			k_timer_start(&silence_timer, K_MSEC(SILENCE_MS), K_NO_WAIT);
		}

		bool flags[4];

		for (int c = 0; c < 4; c++) {
			flags[c] = shown_mask & BIT(c);
		}
		int top = mp_priority(flags);
		bool muted = k_timer_remaining_get(&silence_timer) > 0;

		set_pattern(top < 0 || muted ? 0 : half_ms[top]);
		mp_lamp(top >= 0);

		memcpy(row0, "RATE=    FLOW=    S=    ", sizeof(row0));
		put_number(row0 + 5, 3, now_rate);
		put_number(row0 + 14, 3, CLAMP(pump.flow_mlh, 0, 999));
		put_number(row0 + 20, 2, now_step);
		show(1, shown[1], alarm_line[top < 0 ? 4 : top]);
		show(0, shown[0], row0);
		mp_sleep_us(RENDER_US);
	}
}
