cmake_minimum_required(VERSION 3.20.0)
# find_package(Zephyr) must come first: it selects the target toolchain (and with it the SDK's
# objcopy). With project() first, CMake picks the host compiler and objcopy.
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(qn_node)

target_sources(app PRIVATE src/main.c)