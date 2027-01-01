FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with; gcc is for
# any native helper of the grader.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

# LAB_LEVEL=1: the level 1 starter (given files, four empty modules). LAB_LEVEL=2: the level 2
# starter (the solution of level 1, in levels/2/firmware). A level 1 image holds neither the
# level 2 reference nor the level 1 solution.
ARG LAB_LEVEL=1
WORKDIR /workspace
RUN mkdir -p firmware output renode firmware_seed problem_seed scripts harness/level harness/trusted

COPY trusted/model/ harness/trusted/model/
COPY trusted/tools/ harness/trusted/tools/
COPY trusted/given/ harness/trusted/given/
COPY trusted/native/ harness/trusted/native/
COPY trusted/renode/ harness/trusted/renode/
COPY trusted/node/ harness/trusted/node/
COPY levels/${LAB_LEVEL}/ harness/level/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY firmware/ firmware_seed/
COPY ide/problem/ problem_seed/

# Build the two trusted nodes once here: their ELFs are the same for every seed and the plan
# comes from a binary page loaded before the first instruction.
RUN west build -p always -b stm32f4_disco -d /tmp/build_bus /workspace/harness/trusted/node/bus \
        > /tmp/build_bus.log 2>&1 \
    || { cat /tmp/build_bus.log; exit 1; } \
    && west build -p always -b stm32f4_disco -d /tmp/build_radio /workspace/harness/trusted/node/radio \
        > /tmp/build_radio.log 2>&1 \
    || { cat /tmp/build_radio.log; exit 1; } \
    && mkdir -p harness/trusted/prebuilt \
    && cp /tmp/build_bus/zephyr/zephyr.elf harness/trusted/prebuilt/bus.elf \
    && cp /tmp/build_radio/zephyr/zephyr.elf harness/trusted/prebuilt/radio.elf \
    && rm -rf /tmp/build_bus /tmp/build_radio /tmp/build_bus.log /tmp/build_radio.log

RUN if [ -d harness/level/firmware ]; then rm -rf firmware_seed && mv harness/level/firmware firmware_seed; fi \
    && if [ -d harness/level/problem ]; then rm -rf problem_seed && mv harness/level/problem problem_seed; fi \
    && cp -r firmware_seed/. firmware/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness \
    && find harness -name __pycache__ -type d -prune -exec rm -rf {} +

ENTRYPOINT ["/bin/bash"]
