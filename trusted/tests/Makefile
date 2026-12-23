CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
CPPFLAGS += -I../common

COMMON = ../common/sp_crc32.c ../common/sp_sha256.c ../common/sp_frame.c \
         ../common/sp_image.c ../common/sp_journal.c
HEADERS = $(wildcard ../common/*.h)

all: test_main sp_trace

test_main: test_main.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_main.c $(COMMON)

sp_trace: sp_trace.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ sp_trace.c $(COMMON)

clean:
	rm -f test_main sp_trace

.PHONY: all clean