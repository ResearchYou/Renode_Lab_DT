cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(vangate_smoke_gw)

set(LEAKY 0 CACHE STRING "LEAKY=1 forwards every body frame to the powertrain bus")

set(VG_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../common)

target_sources(app PRIVATE
    src/main.c
    ${VG_COMMON}/vg_codec.c
)
target_include_directories(app PRIVATE ${VG_COMMON})
target_compile_definitions(app PRIVATE LEAKY=${LEAKY})