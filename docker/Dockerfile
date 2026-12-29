FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with; gcc is
# for the host suite of the participant's pure functions.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

# LAB_LEVEL=1: the level 1 starter (given files, four stub modules).  LAB_LEVEL=2: the level 2
# starter (the level 1 solution, in levels/2/firmware).  A level 1 image holds neither the
# level 2 reference nor the level 1 solution.
ARG LAB_LEVEL=1
WORKDIR /workspace
RUN mkdir -p firmware output renode firmware_seed problem_seed scripts harness/level harness/trusted

COPY trusted/model/ harness/trusted/model/
COPY trusted/tools/ harness/trusted/tools/
COPY given/ harness/trusted/given/
COPY trusted/native/ harness/trusted/native/
COPY trusted/renode/ harness/trusted/renode/
COPY trusted/node/ harness/trusted/node/
COPY levels/${LAB_LEVEL}/ harness/level/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY firmware/ firmware_seed/
COPY ide/problem/ problem_seed/

# Build the trusted client and device ELFs once here, for every seed, keeping their symbols.
RUN west build -p always -b stm32f746g_disco -d /tmp/build_client /workspace/harness/trusted/node/client \
        -- -DEXTRA_DTC_OVERLAY_FILE=/workspace/harness/trusted/node/client/app.overlay \
        > /tmp/build_client.log 2>&1 \
    || { cat /tmp/build_client.log; exit 1; } \
    && west build -p always -b stm32f4_disco -d /tmp/build_device /workspace/harness/trusted/node/device \
        -- -DEXTRA_DTC_OVERLAY_FILE=/workspace/harness/trusted/node/device/app.overlay \
        > /tmp/build_device.log 2>&1 \
    || { cat /tmp/build_device.log; exit 1; } \
    && mkdir -p harness/trusted/prebuilt \
    && strip_client=$(sed -n 's/^CMAKE_STRIP:FILEPATH=//p' /tmp/build_client/CMakeCache.txt) \
    && strip_device=$(sed -n 's/^CMAKE_STRIP:FILEPATH=//p' /tmp/build_device/CMakeCache.txt) \
    && "$strip_client" --strip-debug -o harness/trusted/prebuilt/client.elf /tmp/build_client/zephyr/zephyr.elf \
    && "$strip_device" --strip-debug -o harness/trusted/prebuilt/device.elf /tmp/build_device/zephyr/zephyr.elf \
    && rm -rf /tmp/build_client /tmp/build_device /tmp/build_client.log /tmp/build_device.log

RUN if [ -d harness/level/firmware ]; then rm -rf firmware_seed && mv harness/level/firmware firmware_seed; fi \
    && if [ -d harness/level/problem ]; then rm -rf problem_seed && mv harness/level/problem problem_seed; fi \
    && cp -r firmware_seed/. firmware/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness \
    && find harness -name __pycache__ -type d -prune -exec rm -rf {} +

# SPIKE: the kit of dev/kit-pace-marks (f846d762) over the base image's kit.
COPY spike-kit/labkit/ /opt/labkit/labkit/

ENTRYPOINT ["/bin/bash"]