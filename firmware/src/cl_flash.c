/* CargoLog, your driver of the chip CN128.  Given: the SPI setup, the id and a page read.
 * Missing: status, program and erase. */
#include <zephyr/device.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/kernel.h>

#include "cl_flash.h"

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

	(void)err; /* fails only for a wrong spi_config, which the id read at the start shows */
}

uint32_t cl_flash_id(void)
{
	const uint8_t cmd = 0x9f;
	uint8_t id[3] = {0};

	frame(&cmd, 1, NULL, id, 3);
	return ((uint32_t)id[0] << 16) | ((uint32_t)id[1] << 8) | id[2];
}

static void address(uint8_t hdr[4], uint8_t cmd, uint16_t page)
{
	hdr[0] = cmd;
	hdr[1] = (uint8_t)(page >> 8);
	hdr[2] = (uint8_t)page;
	hdr[3] = 0;
}

void cl_flash_read(uint16_t page, uint8_t buf[CL_PAGE])
{
	uint8_t hdr[4];

	address(hdr, 0x03, page);
	frame(hdr, 4, NULL, buf, CL_PAGE);
}

uint8_t cl_flash_status(void)
{
	return 0;
}

bool cl_flash_program(uint16_t page, const uint8_t buf[CL_PAGE])
{
	(void)page;
	(void)buf;
	return false;
}

bool cl_flash_erase(uint8_t sector)
{
	(void)sector;
	return false;
}
