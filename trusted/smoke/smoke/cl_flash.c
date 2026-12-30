/* CargoLog smoke firmware: the driver.  The status is read in a loop with one tick of sleep
 * between reads.  CL_ANSWERS_EARLY: a program returns while the chip is busy.
 * CL_WAITS_THE_DATASHEET_MAXIMUM: sleeps 3 ms or 400 ms instead, then reads the status once.
 * CL_RESETS_IN_A_WRITE: see cl_flash.h. */
#include <cmsis_core.h>
#include <zephyr/device.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "cl_flash.h"

bool cl_flash_reset_next;

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(spi1));
static const struct spi_config cfg = {
	.frequency = 10000000,
	.operation = SPI_OP_MODE_MASTER | SPI_WORD_SET(8) | SPI_TRANSFER_MSB,
	.slave = 0,
	.cs = SPI_CS_CONTROL_INIT(DT_NODELABEL(cn128)),
};

/* One frame: n header bytes, then len data bytes out (tx) or in (rx). */
static void frame(const uint8_t *hdr, size_t n, const uint8_t *tx, uint8_t *rx, size_t len)
{
	const struct spi_buf out[2] = {
		{ .buf = (void *)hdr, .len = n },
		{ .buf = (void *)tx, .len = len },
	};
	const struct spi_buf in[2] = {
		{ .buf = NULL, .len = n },
		{ .buf = rx, .len = len },
	};
	const struct spi_buf_set outs = { .buffers = out, .count = tx ? 2 : 1 };
	const struct spi_buf_set ins = { .buffers = in, .count = 2 };
	int err = spi_transceive(bus, &cfg, &outs, rx ? &ins : NULL);

	if (err) {
		printk("SPI error %d\n", err);
	}
}

uint32_t cl_flash_id(void)
{
	const uint8_t cmd = 0x9f;
	uint8_t id[3] = {0};

	frame(&cmd, 1, NULL, id, 3);
	return ((uint32_t)id[0] << 16) | ((uint32_t)id[1] << 8) | id[2];
}

uint8_t cl_flash_status(void)
{
	const uint8_t cmd = 0x05;
	uint8_t s = 0;

	frame(&cmd, 1, NULL, &s, 1);
	return s;
}

static uint8_t wait_ready(void)
{
	uint8_t s;

	for (;;) {
		s = cl_flash_status();
		if (!(s & 1)) {
			return s;
		}
		k_sleep(K_TICKS(1));
	}
}

/* The status after a program or an erase that may take `max_ms`. */
static uint8_t after(int max_ms)
{
#ifdef CL_WAITS_THE_DATASHEET_MAXIMUM
	k_sleep(K_MSEC(max_ms));
	return cl_flash_status();
#else
	ARG_UNUSED(max_ms);
	return wait_ready();
#endif
}

static void write_enable(void)
{
	const uint8_t cmd = 0x06;

	frame(&cmd, 1, NULL, NULL, 0);
}

static void address(uint8_t hdr[4], uint8_t cmd, uint16_t page)
{
	hdr[0] = cmd;
	hdr[1] = 0;
	hdr[2] = (uint8_t)page;
	hdr[3] = 0;
}

void cl_flash_read(uint16_t page, uint8_t buf[CL_PAGE])
{
	uint8_t hdr[4];

#ifdef CL_ANSWERS_EARLY
	wait_ready();
#endif
	address(hdr, 0x03, page);
	frame(hdr, 4, NULL, buf, CL_PAGE);
}

bool cl_flash_program(uint16_t page, const uint8_t buf[CL_PAGE])
{
	uint8_t hdr[4];

#ifdef CL_ANSWERS_EARLY
	wait_ready();
#endif
	write_enable();
	address(hdr, 0x02, page);
	frame(hdr, 4, buf, NULL, CL_PAGE);
	if (cl_flash_reset_next) {
		NVIC_SystemReset();
	}
#ifdef CL_ANSWERS_EARLY
	return true;
#else
	return !(after(3) & 4);
#endif
}

bool cl_flash_erase(uint8_t sector)
{
	uint8_t hdr[4];

#ifdef CL_ANSWERS_EARLY
	wait_ready();
#endif
	write_enable();
	address(hdr, 0x20, (uint16_t)(sector * CL_PAGES_PER_SECTOR));
	frame(hdr, 4, NULL, NULL, 0);
	return !(after(400) & 4);
}
