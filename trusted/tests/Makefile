CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
CPPFLAGS += -I../common -I../../reference/firmware/include

COMMON = ../common/vg_codec.c
ISOTP = ../common/vg_isotp.c
HEADERS = ../common/vg_codec.h ../common/vangate_dbc.h ../common/vg_isotp.h
GW_COMMON = ../../reference/firmware/src/gw_e2e.c ../../reference/firmware/src/gw_cluster.c ../../reference/firmware/src/gw_doors.c
GW_HEADERS = ../../reference/firmware/include/gw_e2e.h ../../reference/firmware/include/gw_cluster.h ../../reference/firmware/include/gw_doors.h

all: test_main vg_cli test_gw gw_cli test_isotp test_uds

test_main: test_main.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_main.c $(COMMON)

vg_cli: vg_cli.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ vg_cli.c $(COMMON)

test_gw: test_gw.c $(COMMON) $(HEADERS) $(GW_COMMON) $(GW_HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_gw.c $(COMMON) $(GW_COMMON)

gw_cli: gw_cli.c $(COMMON) $(HEADERS) $(GW_COMMON) $(GW_HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ gw_cli.c $(COMMON) $(GW_COMMON)

test_isotp: test_isotp.c $(ISOTP) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_isotp.c $(ISOTP)

test_uds: test_uds.c ../../reference/firmware/src/gw_uds.c ../../reference/firmware/include/gw_uds.h ../../reference/firmware/include/gw_seedkey.h
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_uds.c ../../reference/firmware/src/gw_uds.c

check: test_main test_gw test_isotp test_uds
	./test_main
	./test_gw
	./test_isotp
	./test_uds

clean:
	rm -f test_main vg_cli test_gw gw_cli test_isotp test_uds

.PHONY: all check clean
