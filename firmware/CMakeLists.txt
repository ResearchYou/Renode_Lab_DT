# Harness-owned.
cmake_minimum_required(VERSION 3.20.0)

if(EXISTS ${CMAKE_CURRENT_SOURCE_DIR}/app.conf)
  list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_SOURCE_DIR}/app.conf)
endif()

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(quiettick)

target_include_directories(app PRIVATE include)
target_sources(app PRIVATE src/main.c src/meter_io.c src/meter_pure.c src/app.c)
