/* Yours: the server on Zephyr's sockets. It does nothing yet. Missing:
 * sg_start: the UDP port for the sensors and the TCP port for the clients;
 * sg_serve: take the records in, accept clients, hear their HELLOs and send
 * each client what it asked for, without ever waiting for one client.
 */
#include "sg.h"

int sg_start(void)
{
	return 0;
}

void sg_serve(void)
{
}
