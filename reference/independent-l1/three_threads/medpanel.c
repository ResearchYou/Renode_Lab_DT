/* MedPanel design C: three threads. An input thread samples every 5 ms (50 ms stable-window key
 * debounce), an alarm thread drives row 1 every 100 ms, the main thread drives row 0 every
 * 100 ms, field by field.
 */
#include <zephyr/kernel.h>
#include <stdio.h>

#include <medpanel.h>
#include <mp_pure.h>

#define SAMPLE_US 5000
#define SHOW_US 100000
#define KEY_STABLE_US 50000u

static atomic_t rate = ATOMIC_INIT(60);
static atomic_t step = ATOMIC_INIT(1);
K_MUTEX_DEFINE(display_lock);

static void write_at(uint8_t row, uint8_t col, const char *text, uint8_t n)
{
	k_mutex_lock(&display_lock, K_FOREVER);
	mp_display_write(row, col, text, n);
	k_mutex_unlock(&display_lock);
}

static void input_thread(void *a, void *b, void *c)
{
	uint8_t prev_ab = mp_input_read() & 3u;
	uint8_t seen = 0, accepted = 0;
	uint32_t seen_at = 0;

	while (1) {
		uint8_t in = mp_input_read();
		uint8_t push = (in >> 4) & 1u;
		uint32_t now = mp_now_us();
		int delta = mp_decode_step(prev_ab, in & 3u);

		prev_ab = in & 3u;
		if (delta) {
			int next = (int)atomic_get(&rate) + delta * (int)atomic_get(&step);

			atomic_set(&rate, CLAMP(next, 10, 250));
		}
		if (push != seen) {
			seen = push;
			seen_at = now;
		} else if (seen != accepted && now - seen_at >= KEY_STABLE_US) {
			accepted = seen;
			if (accepted) {
				atomic_set(&step, atomic_get(&step) == 1 ? 10 : 1);
			}
		}
		mp_sleep_us(SAMPLE_US);
	}
}

static void alarm_thread(void *a, void *b, void *c)
{
	static const char *const text[5] = {
		"H OCCLUSION", "H AIR", "M RESERVOIR", "L BATTERY", "NONE",
	};
	int last = -2;

	write_at(1, 0, "ALARM ", 6);
	while (1) {
		struct mp_pump pump;
		bool active[4];

		mp_pump_read(&pump);
		for (uint8_t i = 0; i < 4; i++) {
			active[i] = mp_alarm_true(i, &pump);
		}
		int top = mp_priority(active);

		if (top != last) {
			char field[19];

			last = top;
			snprintf(field, sizeof(field), "%-18s", text[top < 0 ? 4 : top]);
			write_at(1, 6, field, 18);
		}
		mp_sleep_us(SHOW_US);
	}
}

K_THREAD_STACK_DEFINE(input_stack, 1024);
K_THREAD_STACK_DEFINE(alarm_stack, 1536);
static struct k_thread input_data, alarm_data;

static void show_number(uint8_t col, uint8_t width, int value, int *last)
{
	char field[8];

	if (value != *last) {
		*last = value;
		snprintf(field, sizeof(field), "%*d", width, value);
		write_at(0, col, field, width);
	}
}

void mp_app(void)
{
	int shown_rate = -1, shown_flow = -1, shown_step = -1;

	k_thread_create(&input_data, input_stack, K_THREAD_STACK_SIZEOF(input_stack),
			input_thread, NULL, NULL, NULL, K_PRIO_PREEMPT(1), 0, K_NO_WAIT);
	k_thread_create(&alarm_data, alarm_stack, K_THREAD_STACK_SIZEOF(alarm_stack),
			alarm_thread, NULL, NULL, NULL, K_PRIO_PREEMPT(3), 0, K_NO_WAIT);

	write_at(0, 0, "RATE=    FLOW=    S=    ", MP_COLUMNS);
	while (1) {
		struct mp_pump pump;

		mp_pump_read(&pump);
		show_number(5, 3, (int)atomic_get(&rate), &shown_rate);
		show_number(14, 3, CLAMP(pump.flow_mlh, 0, 999), &shown_flow);
		show_number(20, 2, (int)atomic_get(&step), &shown_step);
		mp_sleep_us(SHOW_US);
	}
}
