# CONTRACT FILE: every run compares it byte for byte with the original and stops if it
# differs. Edit only firmware/ghost_protocol.c.
cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(ghosttag_apocalypse C)

target_include_directories(app PRIVATE include)
target_sources(app PRIVATE main.c ghost_protocol.c)
