/*
 * CAN2 stand-in for the e3 gateway: the stock ST driver helper bodies, verbatim from Zephyr 4.4.1
 * `drivers/can/can_stm32_bxcan.c`, under different names, plus the three functions the gateway
 * replaces. Keeping the bodies here instead of calling the driver's (static) ones keeps the
 * `CAN->` register access compiled with the driver's own headers, which the board's MPU setup
 * allows -- (void *)0x4000xxxx does not work in a thread here. Inline in main.c anyway, so the
 * driver's static helpers stay callable. Update with the Zephyr version.
 */

#ifndef CAN_STM32_H_
#define CAN_STM32_H_

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/kernel.h>
#include <zephyr/drivers/pinctrl.h>

/* ---- compiler entry points of the driver (the types are private to its source) ---- */

struct can_stm32_mailbox {
	can_tx_callback_t tx_callback;
	void *callback_arg;
};

struct can_stm32_data {
	struct can_driver_data common;
	struct k_mutex inst_mutex;
	struct k_sem tx_int_sem;
	struct can_stm32_mailbox mb0;
	struct can_stm32_mailbox mb1;
	struct can_stm32_mailbox mb2;
	can_rx_callback_t rx_cb_std[CONFIG_CAN_STM32_BXCAN_MAX_STD_ID_FILTERS];
	can_rx_callback_t rx_cb_ext[CONFIG_CAN_STM32_BXCAN_MAX_EXT_ID_FILTERS];
	void *cb_arg_std[CONFIG_CAN_STM32_BXCAN_MAX_STD_ID_FILTERS];
	void *cb_arg_ext[CONFIG_CAN_STM32_BXCAN_MAX_EXT_ID_FILTERS];
	enum can_state state;
};

struct can_stm32_config {
	struct can_driver_config common;
	CAN_TypeDef *can;
	const struct pinctrl_dev_config *pcfg;
	uint32_t pclken;
	const struct device *phy;
	CAN_TypeDef *master_can;
	void (*config_irq)(CAN_TypeDef *can);
};

int can_stm32_get_capabilities(const struct device *dev, can_mode_t *cap);

int can_stm32_set_timing(const struct device *dev, const struct can_timing *timing);
void can_stm32_remove_rx_filter(const struct device *dev, int filter_id);
int can_stm32_get_state(const struct device *dev, enum can_state *state,
			struct can_bus_err_cnt *err_cnt);
void can_stm32_set_state_change_callback(const struct device *dev,
					 can_state_change_callback_t cb, void *user_data);
int can_stm32_get_core_clock(const struct device *dev, uint32_t *rate);
int can_stm32_get_max_filters(const struct device *dev, bool ide);
int can_stm32_enter_init_mode(CAN_TypeDef *can);
int can_stm32_leave_init_mode(CAN_TypeDef *can);
void can_stm32_signal_tx_complete(const struct device *dev, struct can_stm32_mailbox *mb,
				  int status);

/* ---- copied helpers ---- */

static inline int st_stop(const struct device *dev)
{
	const struct can_stm32_config *cfg = dev->config;
	struct can_stm32_data *data = dev->data;
	CAN_TypeDef *can = cfg->can;
	int ret = 0;

	k_mutex_lock(&data->inst_mutex, K_FOREVER);

	if (!data->common.started) {
		ret = -EALREADY;
		goto unlock;
	}

	ret = can_stm32_enter_init_mode(can);
	if (ret < 0) {
		ret = -EIO;
		goto unlock;
	}

	can_stm32_signal_tx_complete(dev, &data->mb0, -ENETDOWN);
	can_stm32_signal_tx_complete(dev, &data->mb1, -ENETDOWN);
	can_stm32_signal_tx_complete(dev, &data->mb2, -ENETDOWN);
	can->TSR |= CAN_TSR_ABRQ2 | CAN_TSR_ABRQ1 | CAN_TSR_ABRQ0;

	data->common.started = false;

unlock:
	k_mutex_unlock(&data->inst_mutex);

	return ret;
}

static inline int st_start(const struct device *dev)
{
	const struct can_stm32_config *cfg = dev->config;
	struct can_stm32_data *data = dev->data;
	int ret = 0;

	k_mutex_lock(&data->inst_mutex, K_FOREVER);

	if (data->common.started) {
		ret = -EALREADY;
		goto unlock;
	}

	CAN_STATS_RESET(dev);

	ret = can_stm32_leave_init_mode(cfg->can);
	if (ret < 0) {
		ret = -EIO;
		goto unlock;
	}

	data->common.started = true;

unlock:
	k_mutex_unlock(&data->inst_mutex);

	return ret;
}

static inline int st_set_mode(const struct device *dev, can_mode_t mode)
{
	const struct can_stm32_config *cfg = dev->config;
	CAN_TypeDef *can = cfg->can;
	struct can_stm32_data *data = dev->data;
	can_mode_t supported = CAN_MODE_LOOPBACK | CAN_MODE_LISTENONLY | CAN_MODE_ONE_SHOT;

	if ((mode & ~(supported)) != 0) {
		return -ENOTSUP;
	}

	if (data->common.started) {
		return -EBUSY;
	}

	k_mutex_lock(&data->inst_mutex, K_FOREVER);

	if ((mode & CAN_MODE_LOOPBACK) != 0) {
		can->BTR |= CAN_BTR_LBKM;
	} else {
		can->BTR &= ~CAN_BTR_LBKM;
	}

	if ((mode & CAN_MODE_LISTENONLY) != 0) {
		can->BTR |= CAN_BTR_SILM;
	} else {
		can->BTR &= ~CAN_BTR_SILM;
	}

	if ((mode & CAN_MODE_ONE_SHOT) != 0) {
		can->MCR |= CAN_MCR_NART;
	} else {
		can->MCR &= ~CAN_MCR_NART;
	}

	data->common.mode = mode;

	k_mutex_unlock(&data->inst_mutex);

	return 0;
}

/* ---- the gateway's three helpers ---- */

/*
 * The master sees 16 banks with the real CAN2SB=16, which the filter code then never reaches.
 * FMR is shared, so the bridge also lets FINIT through, keeping its own view at 16 for as long
 * as the driver has it set.
 */
static inline void stand_fmr_write(uint32_t value)
{
	volatile uint32_t *fmr = (volatile uint32_t *)0x40006424U;

	*fmr = (value & ~1U) | (16U << 8);
	while ((*fmr & 1U) == 0U && (value & 1U) != 0U) {
		*fmr |= 1U;
	}
}

/* One 32-bit bank 14 filter for the gateway's own id. The slave's FA1R write is dropped by the
 * model, so the bank is made active inside an init mode that can actually be acknowledged. */
static inline int stand_add_rx_filter(const struct device *dev, can_rx_callback_t cb,
				      void *user_data, const struct can_filter *filter)
{
	static uint32_t installed;
	const struct can_stm32_config *cfg = dev->config;
	CAN_TypeDef *can = cfg->can;

	ARG_UNUSED(cb);
	ARG_UNUSED(user_data);
	if (installed != 0U) {
		return 0;
	}
	can->FMR = 0U;
	if (can_stm32_enter_init_mode(can) != 0) {
		return -EIO;
	}
	can->FMR = CAN_FMR_FINIT;
	can->FM1R = 0U;
	can->FFA1R = 0U;
	can->FS1R &= ~(1U << 14);
	can->sFilterRegister[14].FR1 = filter->id << 21 | 1U << 19;
	can->sFilterRegister[14].FR2 = filter->mask << 21 | 1U << 19;
	can->FA1R = 1U << 14;
	can->FMR = 0U;
	(void)can_stm32_leave_init_mode(can);
	installed = 1U;
	return 0;
}

/*
 * The slave's registers work, so the frame is filled from this side: TFR in mailbox bit 24 is 1
 * when the model wants TI/TD to be poked for the next one. The driver's set_filter() does not
 * read data back, so a stand-in send() is enough.
 */
static inline int stand_send(const struct device *dev, const struct can_frame *frame,
			     k_timeout_t timeout, can_tx_callback_t callback, void *user_data)
{
	const struct can_stm32_config *cfg = dev->config;
	const struct can_stm32_data *data = dev->data;
	CAN_TypeDef *can = cfg->can;
	int64_t deadline = k_uptime_get() + k_ticks_to_ms_floor64(timeout.ticks);
	uint32_t seq;

	ARG_UNUSED(callback);
	ARG_UNUSED(user_data);
	ARG_UNUSED(data);
	while ((can->TSR & CAN_TSR_TME) == 0U) {
		if (k_uptime_get() > deadline) {
			return -EAGAIN;
		}
		k_sleep(K_MSEC(1));
	}
	seq = ((can->TSR >> 24) & 3U) ^ 3U;
	can->sTxMailBox[seq].TIR = frame->id << CAN_TI0R_STID_Pos;
	can->sTxMailBox[seq].TDTR = frame->dlc | (uint32_t)k_uptime_get() << 16;
	for (uint32_t i = 0; i < 4U && i < frame->dlc; i++) {
		can->sTxMailBox[seq].TDLR |= (uint32_t)frame->data[i] << (8U * i);
	}
	for (uint32_t i = 4U; i < 8U && i < frame->dlc; i++) {
		can->sTxMailBox[seq].TDHR |= (uint32_t)frame->data[i] << (8U * (i - 4U));
	}
	can->TSR |= 1U << (seq + 8U);
	return 0;
}

#endif /* CAN_STM32_H_ */