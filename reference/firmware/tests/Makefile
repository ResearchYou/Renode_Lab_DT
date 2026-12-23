CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
CPPFLAGS += -I../include -I../src

SRC = ../src/pg_codec.c ../src/supervision.c ../src/inputs.c ../src/twohand.c \
      ../src/stroke.c ../src/valvemon.c ../src/crossmon.c ../src/scan.c
HEADERS = $(wildcard ../include/*.h ../src/*.h)

all: test_gate codec_dump

test_gate: test_gate.c test_gate_ext.c $(SRC) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -Wno-unused-function -o $@ test_gate.c test_gate_ext.c $(SRC)

codec_dump: codec_dump.c $(SRC) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ codec_dump.c $(SRC)

clean:
	rm -f test_gate codec_dump

.PHONY: all clean