cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(pressguard_spike)
# The evidence log needs a timestamp the analysis can anchor. Zephyr 4.4.1
# prints "Booting Zephyr OS build v4.4.1" without the build time unless the
# application has a VERSION; the image's headers come from a later 4.4.1, whose
# format is "v4.4.1-<build date> <time>". Can be dropped once a run boots within 2 s.
set(APP_VERSION 1.0.0)

target_sources(app PRIVATE src/main.c src/codec.c src/frames.c src/log.c src/roles.c)