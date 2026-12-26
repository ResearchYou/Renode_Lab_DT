cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(carpatsat_silent_obc)
target_sources(app PRIVATE src/sleep.c)
