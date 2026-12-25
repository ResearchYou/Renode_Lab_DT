cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(carpatsat_obc)

# The four modules of the computer. In a participant tree they sit in src/ with the given files.
if(NOT DEFINED OBC_MODULE_DIR)
  set(OBC_MODULE_DIR ${CMAKE_CURRENT_SOURCE_DIR}/src)
endif()

target_include_directories(app PRIVATE include)
target_sources(app PRIVATE
  src/main.c src/bench.c src/hmac_sha256.c src/crc32.c
  src/planner.c src/record.c src/fault.c
  ${OBC_MODULE_DIR}/ccsds.c ${OBC_MODULE_DIR}/telecommand.c
  ${OBC_MODULE_DIR}/modes.c ${OBC_MODULE_DIR}/housekeeping.c)
