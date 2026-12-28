cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(stackwatch)

zephyr_include_directories(include)
target_sources(app PRIVATE
	src/main.c
	src/jobs.c
	src/watch_io.c
	src/sites.S
	src/watch_pure.c
	src/watch.c
)
# The grader and run.sh pass -DSW_JOB_HOOKS=0 at level 1: the hooks are the harness's there.
if(DEFINED SW_JOB_HOOKS AND NOT SW_JOB_HOOKS)
  target_compile_definitions(app PRIVATE SW_NO_JOB_HOOKS)
endif()
