# The reference computer: the given application with the four modules of this directory.
cmake_minimum_required(VERSION 3.20.0)
set(GIVEN ${CMAKE_CURRENT_SOURCE_DIR}/../../trusted/given)
set(CONF_FILE ${GIVEN}/prj.conf)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(carpatsat_reference)

target_include_directories(app PRIVATE ${GIVEN}/include)
target_sources(app PRIVATE
  ${GIVEN}/src/main.c ${GIVEN}/src/bench.c ${GIVEN}/src/hmac_sha256.c ${GIVEN}/src/crc32.c
  ${GIVEN}/src/planner.c ${GIVEN}/src/record.c ${GIVEN}/src/fault.c
  src/ccsds.c src/telecommand.c src/modes.c src/housekeeping.c)
