#include "roles.h"

#include "codec.h"

uint32_t pg_conn_id(uint8_t src, uint8_t dst, uint8_t type)
{
	switch (type) {
	case PG_TYPE_INPUT:
		if (dst == ADDR_A && (src == ADDR_IO || src == ADDR_B)) {
			return CONN_IO_A;
		}
		if (dst == ADDR_B && (src == ADDR_IO || src == ADDR_A)) {
			return CONN_IO_B;
		}
		return 0u;
	case PG_TYPE_OUTPUT:
		if (src == ADDR_A && (dst == ADDR_IO || dst == ADDR_B)) {
			return CONN_A_IO;
		}
		if (src == ADDR_B && (dst == ADDR_IO || dst == ADDR_A)) {
			return CONN_B_IO;
		}
		return 0u;
	case PG_TYPE_XSTATE:
		if (src == ADDR_A && dst == ADDR_B) {
			return CONN_AB;
		}
		if (src == ADDR_B && dst == ADDR_A) {
			return CONN_BA;
		}
		return 0u;
	case PG_TYPE_STATUS:
	case PG_TYPE_HMI:
		/* Not in the datasheet: the spike keys status and HMI frames by type. */
		return 0u;
	default:
		return 0u;
	}
}

bool role_wants(uint8_t role, uint8_t src, uint8_t dst, uint8_t type)
{
	switch (role) {
	case ROLE_CH_A:
		return dst == ADDR_A || (src == ADDR_B && type == PG_TYPE_XSTATE);
	case ROLE_CH_B:
		return dst == ADDR_B || (src == ADDR_A && type == PG_TYPE_XSTATE);
	case ROLE_PLANT:
		return dst == ADDR_IO || src == ADDR_IO;
	case ROLE_HMI:
		return dst == ADDR_HMI || src == ADDR_HMI;
	default:
		return false;
	}
}

uint8_t role_addr(uint8_t role)
{
	if (role == ROLE_CH_A) {
		return ADDR_A;
	}
	return role == ROLE_CH_B ? ADDR_B : ADDR_IO;
}