cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(sg_s)

if(NOT DEFINED SG_DESIGN)
  set(SG_DESIGN 0)
endif()
if(NOT DEFINED SG_KEEP_DEAD)
  set(SG_KEEP_DEAD 0)
endif()
if(NOT DEFINED SG_KEEPALIVE)
  set(SG_KEEPALIVE 0)
endif()

target_include_directories(app PRIVATE ..)
target_compile_definitions(app PRIVATE
  SG_DESIGN=${SG_DESIGN}
  SG_KEEP_DEAD=${SG_KEEP_DEAD}
  SG_KEEPALIVE=${SG_KEEPALIVE})
target_sources(app PRIVATE src/main.c)
