/* The gateway.  Starter: accepts ONE client and answers every request with exception 0x0B
 * (gateway target device failed to respond).  It never uses the RS-485 bus.
 */
#include <zephyr/net/socket.h>

#include "gateway.h"
#include "gw_bus.h"
#include "mbap.h"
#include "rtu.h"

/* TODO 9: send one RTU request to `unit` and return its reply PDU length, negative when no
 * usable reply came; copy that PDU into `reply`.
 */
static int transact(uint8_t unit, const uint8_t *pdu, size_t n, uint8_t *reply)
{
	(void)unit;
	(void)pdu;
	(void)n;
	(void)reply;
	return -1;
}

/* TODO 10: answer a request with an exception reply carrying its transaction id and unit id,
 * function | 0x80 and the code.  The starter sends 0x0B to every request; forward a device's
 * exception PDU unchanged and use 0x0B only when no usable reply came.
 */
static bool answer_exception(int fd, uint16_t tid, uint8_t unit, uint8_t function, uint8_t code)
{
	uint8_t out[9] = {(uint8_t)(tid >> 8), (uint8_t)tid, 0, 0, 0, 3, unit,
			  (uint8_t)(function | 0x80), code};

	return zsock_send(fd, out, sizeof(out), 0) == (ssize_t)sizeof(out);
}

/* TODO 11: serve TWO clients at once, each with its own connection and receive buffer, one bus
 * transaction at a time; the starter accepts one client, takes one recv as one request and
 * never touches the bus.
 */
void gateway_run(void)
{
	struct sockaddr_in any = {.sin_family = AF_INET, .sin_port = htons(502),
				  .sin_addr.s_addr = htonl(INADDR_ANY)};
	uint8_t buf[2 * 260];
	int server = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);

	if (server < 0 || zsock_bind(server, (struct sockaddr *)&any, sizeof(any)) < 0 ||
	    zsock_listen(server, 2) < 0) {
		return;
	}
	for (;;) {
		int fd = zsock_accept(server, NULL, NULL);

		if (fd < 0) {
			continue;
		}
		for (;;) {
			ssize_t n = zsock_recv(fd, buf, sizeof(buf), 0);

			if (n <= 0) {
				break;
			}
			if (n >= 8) {
				uint16_t tid = (uint16_t)((buf[0] << 8) | buf[1]);

				answer_exception(fd, tid, buf[6], buf[7], 0x0B);
			}
		}
		zsock_close(fd);
	}
}