/* Addresses, with the classic names and Zephyr 4's net_ names. */
#ifndef TWIN_ZEPHYR_NET_IP_H
#define TWIN_ZEPHYR_NET_IP_H

#include <stddef.h>
#include <stdint.h>

#define AF_INET 1
#define SOCK_STREAM 1
#define IPPROTO_TCP 6
#define INADDR_ANY 0u
#define NET_AF_INET AF_INET
#define NET_SOCK_STREAM SOCK_STREAM
#define NET_IPPROTO_TCP IPPROTO_TCP

typedef unsigned short sa_family_t;
typedef uint32_t socklen_t;

struct in_addr {
	union {
		uint8_t s4_addr[4];
		uint32_t s_addr;
	};
};

struct sockaddr {
	sa_family_t sa_family;
	char data[14];
};

struct sockaddr_in {
	sa_family_t sin_family;
	uint16_t sin_port;
	struct in_addr sin_addr;
};

#define net_in_addr in_addr
#define net_sockaddr sockaddr
#define net_sockaddr_in sockaddr_in
#define net_socklen_t socklen_t

#define htons(v) __builtin_bswap16(v)
#define ntohs(v) __builtin_bswap16(v)
#define htonl(v) __builtin_bswap32(v)
#define ntohl(v) __builtin_bswap32(v)
#define net_htons htons
#define net_ntohs ntohs
#define net_htonl htonl
#define net_ntohl ntohl

int net_addr_pton(sa_family_t family, const char *src, void *dst);

#endif
