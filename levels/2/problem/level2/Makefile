CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
LIBS ?= -lm

all: test_level2
	./test_level2

test_level2: test_level2.c test_quakenet.c ../src/quakenet.c ../include/quakenet.h ../include/quakenet2.h
	$(CC) $(CFLAGS) -I../include -o $@ test_level2.c ../src/quakenet.c $(LIBS)

clean:
	rm -f test_level2

.PHONY: all clean
