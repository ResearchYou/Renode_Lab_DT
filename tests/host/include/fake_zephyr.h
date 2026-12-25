/* The few Zephyr calls the trusted nodes make, on a virtual clock, so that their main.c runs on the
 * host unchanged. Frames come from standard input (fake_zephyr.c). Instructions take no time here:
 * this checks the logic of a node, not the order of two interrupts. */
#ifndef FAKE_ZEPHYR_H
#define FAKE_ZEPHYR_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define ARG_UNUSED(x) (void)(x)
#define DEVICE_DT_GET(x) (&fake_device)
#define DT_NODELABEL(x) x
struct device { int unused; };
extern const struct device fake_device;
bool device_is_ready(const struct device *dev);
/* The plan page of a trusted node: fake_zephyr.c reads it from the file $CS_PAGE names. */
extern uint8_t host_page[0x2000];

typedef struct { int64_t ms; bool absolute; } k_timeout_t;
#define K_MSEC(x) ((k_timeout_t){(x), false})
#define K_TIMEOUT_ABS_MS(x) ((k_timeout_t){(x), true})
int64_t k_uptime_get(void);
void k_sleep(k_timeout_t t);
struct k_sem { unsigned int count, limit; };
#define K_SEM_DEFINE(name, initial, max) struct k_sem name = {initial, max}
void k_sem_give(struct k_sem *sem);
int k_sem_take(struct k_sem *sem, k_timeout_t t);

#define K_NO_WAIT K_MSEC(0)
struct k_msgq { char *buf; size_t size; unsigned int max, used, head; };
#define K_MSGQ_DEFINE(name, msg_size, max_msgs, align)                  \
	static char name##_buf[(msg_size) * (max_msgs)];                \
	struct k_msgq name = {name##_buf, (msg_size), (max_msgs), 0, 0}
int k_msgq_put(struct k_msgq *q, const void *data, k_timeout_t t);
int k_msgq_get(struct k_msgq *q, void *data, k_timeout_t t);

/* Delayed work and RAM that a reset does not initialise; only trusted/native/host.c has them. */
struct k_work { int unused; };
typedef void (*k_work_handler_t)(struct k_work *work);
struct k_work_delayable {
	struct k_work work;
	k_work_handler_t handler;
	int64_t due;
	bool pending;
	struct k_work_delayable *next;
};
#define K_WORK_DELAYABLE_DEFINE(name, fn) struct k_work_delayable name = {.handler = (fn)}
int k_work_reschedule(struct k_work_delayable *work, k_timeout_t delay);
#define __noinit __attribute__((section("host_noinit")))

unsigned int irq_lock(void);
void irq_unlock(unsigned int key);
int printk(const char *fmt, ...);

#define CAN_FRAME_IDE 1u
#define CAN_FRAME_RTR 2u
#define CAN_FILTER_IDE 1u
#define CAN_STD_ID_MASK 0x7ffu
#define CAN_EXT_ID_MASK 0x1fffffffu
#define CAN_MODE_NORMAL 0
enum can_state { CAN_STATE_ERROR_ACTIVE };
struct can_bus_err_cnt { uint8_t tx_err_cnt, rx_err_cnt; };
struct can_frame { uint32_t id; uint8_t dlc, flags; uint8_t data[8]; };
struct can_filter { uint32_t id, mask; uint8_t flags; };
typedef void (*can_rx_callback_t)(const struct device *, struct can_frame *, void *);
int can_set_mode(const struct device *dev, int mode);
int can_start(const struct device *dev);
int can_send(const struct device *dev, const struct can_frame *f, k_timeout_t t, void *cb, void *arg);
int can_add_rx_filter(const struct device *dev, can_rx_callback_t cb, void *arg, const struct can_filter *f);
int can_get_state(const struct device *dev, enum can_state *state, struct can_bus_err_cnt *cnt);
#endif
