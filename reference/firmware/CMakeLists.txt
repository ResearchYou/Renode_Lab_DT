cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(halo_fc)

target_include_directories(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_sources(app PRIVATE
    src/main.c
    src/bus_sched.c
    src/uplink.c
    src/telemetry.c
    src/compress.c
    src/meteo.c
    src/atmosphere.c
    src/infobus.c
    src/logbook.c
    src/params.c
    src/trace.c
    src/frame.c
)