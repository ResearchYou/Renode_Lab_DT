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
