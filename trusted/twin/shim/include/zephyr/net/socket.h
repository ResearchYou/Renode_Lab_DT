/* The zsock_ calls of a TCP server and client. No BSD names: a plain socket() fails the build. */
#ifndef TWIN_ZEPHYR_SOCKET_H
#define TWIN_ZEPHYR_SOCKET_H

#include <errno.h>
#include <sys/types.h>

#include <zephyr/kernel.h>
#include <zephyr/net/net_ip.h>

#define ZSOCK_POLLIN 0x01
#define ZSOCK_POLLOUT 0x04
#define ZSOCK_POLLERR 0x08
#define ZSOCK_POLLHUP 0x10
#define ZSOCK_POLLNVAL 0x20

#define ZSOCK_MSG_DONTWAIT 0x40

#define SOL_SOCKET 1
#define SO_REUSEADDR 2
#define SO_RCVTIMEO 20
#define SO_SNDTIMEO 21
#define TCP_NODELAY 1
#define ZSOCK_SOL_SOCKET SOL_SOCKET
#define ZSOCK_SO_REUSEADDR SO_REUSEADDR
#define ZSOCK_SO_RCVTIMEO SO_RCVTIMEO
#define ZSOCK_SO_SNDTIMEO SO_SNDTIMEO
#define ZSOCK_TCP_NODELAY TCP_NODELAY

struct zsock_timeval {
	int64_t tv_sec;
	int64_t tv_usec;
};

struct zsock_pollfd {
	int fd;
	short events;
	short revents;
};

int zsock_socket(int family, int type, int proto);
int zsock_bind(int fd, const struct sockaddr *addr, socklen_t len);
int zsock_listen(int fd, int backlog);
int zsock_accept(int fd, struct sockaddr *addr, socklen_t *len);
int zsock_connect(int fd, const struct sockaddr *addr, socklen_t len);
ssize_t zsock_recv(int fd, void *buf, size_t len, int flags);
ssize_t zsock_send(int fd, const void *buf, size_t len, int flags);
int zsock_close(int fd);
int zsock_poll(struct zsock_pollfd *fds, int nfds, int timeout_ms);
int zsock_setsockopt(int fd, int level, int name, const void *value, socklen_t len);

#endif
