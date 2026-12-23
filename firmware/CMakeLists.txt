cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(quad_reference_fc)

target_include_directories(app PRIVATE include)
target_sources(app PRIVATE
    src/hub.c
    src/fusion.c
    src/control.c
    src/health.c
    src/motors.c
)