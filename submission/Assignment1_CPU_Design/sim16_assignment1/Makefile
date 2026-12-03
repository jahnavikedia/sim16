# Makefile -- build, run and test SIM16
#
#   make         build sim16 and test_cpu
#   make run     build, then run ./sim16 (this assignment's programs)
#   make test    build, then run the unit tests
#   make clean   remove built files
#
# Without make:
#   cc -std=c99 -Wall -o sim16 src/main.c src/text.c src/cpu.c src/loader.c \
#      src/assembler.c src/programs.c src/printer.c
#   cc -std=c99 -Wall -o test_cpu tests/test_cpu.c src/text.c src/cpu.c src/loader.c \
#      src/assembler.c src/programs.c src/printer.c

CC     = cc
CFLAGS = -std=c99 -Wall -Wextra -pedantic

# Every source file except the two main() files
SRC = src/text.c src/cpu.c src/loader.c src/assembler.c src/programs.c src/printer.c

all: sim16 test_cpu

sim16: src/main.c $(SRC) src/*.h
	$(CC) $(CFLAGS) -o sim16 src/main.c $(SRC)

test_cpu: tests/test_cpu.c $(SRC) src/*.h
	$(CC) $(CFLAGS) -o test_cpu tests/test_cpu.c $(SRC)

run: sim16
	./sim16

test: test_cpu
	./test_cpu

clean:
	rm -f sim16 test_cpu

.PHONY: all run test clean

