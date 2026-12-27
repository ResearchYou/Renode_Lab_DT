cmake_minimum_required(VERSION 3.20)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(exti_probe)
target_sources(app PRIVATE src/main.c)
# plan.h is written by run.py, which also writes the Renode script from the same table
target_include_directories(app PRIVATE ${PLAN_DIR})
