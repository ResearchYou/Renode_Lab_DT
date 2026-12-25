cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(vangate_gateway)

target_sources(app PRIVATE
    src/main.c
    src/vg_can.c
    src/vg_log.c
    src/vg_codec.c
    src/gw_e2e.c
    src/gw_cluster.c
    src/gw_doors.c
    src/gw_isotp.c
    src/gw_uds.c
)
target_include_directories(app PRIVATE include src)
