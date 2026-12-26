# Given. The application is this directory's files plus your src/*.c and src/rtu_rx.h.
cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(coldgate_gw)
target_include_directories(app PRIVATE include src)
file(GLOB app_sources src/*.c)
target_sources(app PRIVATE ${app_sources})
