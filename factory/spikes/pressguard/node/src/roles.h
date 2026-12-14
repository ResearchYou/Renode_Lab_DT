/* The role word, addresses, connection ids and who listens to what. */

#ifndef PG_ROLES_H
#define PG_ROLES_H

#include <stdbool.h>
#include <stdint.h>

#define ROLE_ADDR 0x080FC000u
#define ROLE_MASK 0xFFu
#define EXP_SHIFT 8

enum role {
	ROLE_CH_A = 0x0Au,
	ROLE_CH_B = 0x0Bu,
	ROLE_PLANT = 0x02u,
	ROLE_NETWORK = 0x03u,
	ROLE_HMI = 0x04u,
};

/* Wire addresses of the endpoints. */
#define ADDR_A 0x0Au
#define ADDR_B 0x0Bu
#define ADDR_IO 0x10u
#define ADDR_HMI 0x40u

/* Connection ids. Press 2's IO block uses 0x52A00001/2, which the spike never sends. */
#define CONN_IO_A 0x51A00001u
#define CONN_IO_B 0x51A00002u
#define CONN_A_IO 0x51A00011u
#define CONN_B_IO 0x51A00012u
#define CONN_AB 0x51A000ABu
#define CONN_BA 0x51A000BAu

/* The connection a frame belongs to, 0 when ``src`` never sends ``type`` to ``dst``. */
uint32_t pg_conn_id(uint8_t src, uint8_t dst, uint8_t type);
/* Does this role take in frames ``src`` -> ``dst`` of ``type``? */
bool role_wants(uint8_t role, uint8_t src, uint8_t dst, uint8_t type);
/* The plant's transport address for a channel role. */
uint8_t role_addr(uint8_t role);

#endif