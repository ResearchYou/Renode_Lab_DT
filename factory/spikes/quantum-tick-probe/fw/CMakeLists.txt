cmake_minimum_required(VERSION 3.20)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(quantum_tick_probe)
target_sources(app PRIVATE src/main.c)
