CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
CPPFLAGS += -I../include -DCHAIN_HOST_TEST

all: test_bms

test_bms: test_bms.c test_proto.c test_common.h ../src/chain.c ../src/proto.c ../include/chain.h ../include/proto.h
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_bms.c test_proto.c ../src/chain.c ../src/proto.c

clean:
	rm -f test_bms

.PHONY: all clean
