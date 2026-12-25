# The level 2 reference computer: the level 1 reference with planner.c, record.c and fault.c of its
# own in place of the given ones.
cmake_minimum_required(VERSION 3.20.0)
set(GIVEN ${CMAKE_CURRENT_SOURCE_DIR}/../../trusted/given)
set(LEVEL1 ${CMAKE_CURRENT_SOURCE_DIR}/../firmware/src)
set(CONF_FILE ${GIVEN}/prj.conf)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(carpatsat_reference_level2)

target_include_directories(app PRIVATE ${GIVEN}/include)
target_sources(app PRIVATE
  ${GIVEN}/src/main.c ${GIVEN}/src/bench.c ${GIVEN}/src/hmac_sha256.c ${GIVEN}/src/crc32.c
  ${LEVEL1}/ccsds.c ${LEVEL1}/telecommand.c ${LEVEL1}/modes.c ${LEVEL1}/housekeeping.c
  src/planner.c src/record.c src/fault.c)
