cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(timecage LANGUAGES C)

target_sources(app PRIVATE src/main.c src/cage.c src/sched.c src/sched_pure.c)
target_include_directories(app PRIVATE include)
