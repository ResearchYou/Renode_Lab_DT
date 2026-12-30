/* MedPanel level 2, design C: a sampler thread posts key presses to a queue, an alarm thread
 * runs one four-state machine per condition and the buzzer, the main thread renders.
 * Silence 2.1 s; the buzzer pattern goes on when the priority changes.
 */
#include <zephyr/kernel.h>
#include <stdio.h>
#include <string.h>

#include <medpanel.h>
#include <mp_pure.h>

#define SAMPLE_US 5000
#define ALARM_US 10000
#define RENDER_US 50000
#define QUALIFY_US 100000u
#define SILENCE_US 2100000u

enum state { IDLE, RISING, ON, FALLING };
enum key { KEY_SILENCE, KEY_ACK };

static atomic_t rate = ATOMIC_INIT(60);
static atomic_t step = ATOMIC_INIT(1);
static atomic_t top_alarm = ATOMIC_INIT(-1);
K_MSGQ_DEFINE(presses, sizeof(uint8_t), 8, 1);

static void sampler(void *a, void *b, void *c)
{
	struct mp_debounce db[3];
	uint8_t prev_ab = mp_input_read() & 3u;

	for (int k = 0; k < 3; k++) {
		mp_debounce_init(&db[k]);
	}
	while (1) {
		uint8_t in = mp_input_read();
		uint32_t now = mp_now_us();
		int delta = mp_decode_step(prev_ab, in & 3u);

		prev_ab = in & 3u;
		if (delta) {
			int next = (int)atomic_get(&rate) + delta * (int)atomic_get(&step);

			atomic_set(&rate, CLAMP(next, 10, 250));
		}
		for (uint8_t k = 0; k < 3; k++) {
			uint8_t level;

			if (!mp_debounce_step(&db[k], (in >> (2 + k)) & 1u, now, &level) ||
			    !level) {
				continue;
			}
			if (k == 2) {
				atomic_set(&step, atomic_get(&step) == 1 ? 10 : 1);
			} else {
				(void)k_msgq_put(&presses, &k, K_NO_WAIT);
			}
		}
		mp_sleep_us(SAMPLE_US);
	}
}

struct condition {
	enum state state;
	bool latched;
	uint32_t since;
};

static bool past_clear(int c, const struct mp_pump *p)
{
	switch (c) {
	case 0: return p->pressure_mmhg <= 400;
	case 1: return p->air_ul <= 40;
	case 2: return p->reservoir_ml >= 45;
	default: return p->battery_pct >= 25;
	}
}

static void advance(struct condition *k, bool trip, bool safe, uint32_t now)
{
	switch (k->state) {
	case IDLE:
		if (trip) {
			k->state = RISING;
			k->since = now;
		}
		break;
	case RISING:
		if (!trip) {
			k->state = IDLE;
		} else if (now - k->since >= QUALIFY_US) {
			k->state = ON;
			k->latched = true;
		}
		break;
	case ON:
		if (safe) {
			k->state = FALLING;
			k->since = now;
		}
		break;
	case FALLING:
		if (!safe) {
			k->state = ON;
		} else if (now - k->since >= QUALIFY_US) {
			k->state = IDLE;
		}
		break;
	}
}

static void alarms(void *a, void *b, void *c)
{
	static const uint32_t half_us[4] = { 100000u, 100000u, 250000u, 500000u };
	struct condition cond[4] = { 0 };
	bool silenced = false, buzzing = false;
	int level = 0;
	uint32_t silenced_at = 0, toggled_at = 0;

	while (1) {
		struct mp_pump pump;
		bool shown[4];
		uint32_t now = mp_now_us();
		uint8_t press;

		mp_pump_read(&pump);
		for (int i = 0; i < 4; i++) {
			advance(&cond[i], mp_alarm_true(i, &pump), past_clear(i, &pump), now);
		}
		while (k_msgq_get(&presses, &press, K_NO_WAIT) == 0) {
			bool any = false;

			for (int i = 0; i < 4; i++) {
				if (press == KEY_ACK) {
					cond[i].latched = false;
				}
				any = any || cond[i].latched || cond[i].state >= ON;
			}
			if (press == KEY_SILENCE && any) {
				silenced = true;
				silenced_at = now;
			}
		}
		if (silenced && now - silenced_at >= SILENCE_US) {
			silenced = false;
		}
		for (int i = 0; i < 4; i++) {
			shown[i] = cond[i].latched || cond[i].state >= ON;
		}
		int top = mp_priority(shown);

		atomic_set(&top_alarm, top);
		mp_lamp(top >= 0);
		if (top < 0 || silenced) {
			buzzing = false;
			level = 0;
		} else if (!buzzing) {
			buzzing = true;
			level = 1;
			toggled_at = now;
		} else if (now - toggled_at >= half_us[top]) {
			level = !level;
			toggled_at = now;
		}
		mp_buzzer(level);
		mp_sleep_us(ALARM_US);
	}
}

K_THREAD_STACK_DEFINE(sampler_stack, 1024);
K_THREAD_STACK_DEFINE(alarm_stack, 1536);
static struct k_thread sampler_data, alarm_data;

void mp_app(void)
{
	static const char *const text[5] = {
		"H OCCLUSION", "H AIR", "M RESERVOIR", "L BATTERY", "NONE",
	};
	char old[2][MP_COLUMNS + 1] = { "", "" };

	k_thread_create(&sampler_data, sampler_stack, K_THREAD_STACK_SIZEOF(sampler_stack),
			sampler, NULL, NULL, NULL, K_PRIO_PREEMPT(1), 0, K_NO_WAIT);
	k_thread_create(&alarm_data, alarm_stack, K_THREAD_STACK_SIZEOF(alarm_stack),
			alarms, NULL, NULL, NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);
	k_thread_priority_set(k_current_get(), K_PRIO_PREEMPT(3));

	while (1) {
		struct mp_pump pump;
		char line[2][MP_COLUMNS + 1], tmp[MP_COLUMNS + 1];
		int top = (int)atomic_get(&top_alarm);

		mp_pump_read(&pump);
		snprintf(tmp, sizeof(tmp), "RATE=%3d FLOW=%3d S=%2d", (int)atomic_get(&rate),
			 CLAMP(pump.flow_mlh, 0, 999), (int)atomic_get(&step));
		snprintf(line[0], sizeof(line[0]), "%-24s", tmp);
		snprintf(tmp, sizeof(tmp), "ALARM %s", text[top < 0 ? 4 : top]);
		snprintf(line[1], sizeof(line[1]), "%-24s", tmp);
		for (uint8_t row = 0; row < 2; row++) {
			if (strcmp(line[row], old[row]) != 0) {
				strcpy(old[row], line[row]);
				mp_display_write(row, 0, line[row], MP_COLUMNS);
			}
		}
		mp_sleep_us(RENDER_US);
	}
}
