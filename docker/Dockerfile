# Level of the image: 1, or 2 with --build-arg QN_LEVEL=2. Another value stops the build: there is
# no such stage.
ARG QN_LEVEL=1

FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.8.0 AS common

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# util-linux: labkit.sandbox gives the participant's build an empty network with unshare.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /workspace/output
WORKDIR /workspace

# Contract section 3: the trusted harness (network controller, generator, tools) lives in
# /workspace/harness, never under the participant's firmware, problem or renode paths. The
# reference solution of the image's level, the mutants and the red team are not copied into it.
COPY trusted/ /workspace/harness/
COPY docker/scripts/ /workspace/scripts/
COPY renode/ /workspace/renode/

# What the participant starts from. Level 2 goes on in the solution of level 1, unchanged; an image
# of level 1 holds nothing of this stage. No image holds reference/station_l2.
FROM common AS level-1
COPY firmware/ /workspace/firmware/
COPY firmware/ /workspace/firmware_seed/
COPY ide/problem/ /workspace/problem_seed/
RUN echo 1 > /workspace/harness/level

FROM common AS level-2
COPY reference/station/ /workspace/firmware/
COPY reference/station/ /workspace/firmware_seed/
COPY levels/2/given/quakenet2.h /workspace/firmware/include/
COPY levels/2/given/test_level2.c /workspace/firmware/tests/
COPY levels/2/given/Makefile /workspace/firmware/tests/
COPY levels/2/given/quakenet2.h /workspace/firmware_seed/include/
COPY levels/2/given/test_level2.c /workspace/firmware_seed/tests/
COPY levels/2/given/Makefile /workspace/firmware_seed/tests/
COPY levels/2/problem/ /workspace/problem_seed/
COPY ide/problem/problem.md /workspace/problem_seed/level1/problem.md
RUN echo 2 > /workspace/harness/level

FROM level-${QN_LEVEL}

# Prebuilt: the trusted n7, and Zephyr's cache of compiler probes, which saves a graded run most of
# its configure time. No object code of the station is kept.
RUN west build -p always -b stm32f4_disco -d /tmp/n7 /workspace/harness/n7 -- \
        -DUSER_CACHE_DIR=/workspace/harness/zcache \
    && cp /tmp/n7/zephyr/zephyr.elf /workspace/harness/n7.elf \
    && west build -p always -b stm32f4_disco -d /tmp/station /workspace/firmware -- \
        -DUSER_CACHE_DIR=/workspace/harness/zcache \
    && rm -rf /tmp/n7 /tmp/station

# Everything belongs to root. The harness is closed to the participant's user (labkit.sandbox,
# a user of its own): it holds the generator, the host suite's expected values and a replay of the
# detector. The sandbox checks this before it runs anything.
RUN chmod +x /workspace/scripts/*.sh /workspace/harness/tools/*.sh /workspace/harness/tools/*.py \
    && chown -R root:root /workspace \
    && chmod -R go-w /workspace \
    && chmod -R go-rwx /workspace/harness

ENTRYPOINT ["/bin/bash"]
