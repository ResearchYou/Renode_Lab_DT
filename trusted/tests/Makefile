CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2 -ffp-contract=off
CPPFLAGS += -I../common
LDLIBS += -lm

COMMON = ../common/halo_frame.c ../common/halo_msgs.c ../common/halo_science.c \
         ../common/halo_rice.c ../common/halo_atmo.c ../common/halo_params.c
HEADERS = $(wildcard ../common/*.h)

all: test_main vectors

test_main: test_main.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_main.c $(COMMON) $(LDLIBS)

vectors: vectors.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ vectors.c $(COMMON) $(LDLIBS)

clean:
	rm -f test_main vectors

.PHONY: all clean