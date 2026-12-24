FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.4.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# util-linux: labkit.sandbox gives the participant's build an empty network with unshare.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /workspace/output
WORKDIR /workspace

# Contract section 3: the trusted harness (network controller, generator, tools) lives in
# /workspace/harness, never under the participant's firmware, problem or renode paths. The
# reference solution, the mutants and the red team are not copied into the image.
COPY trusted/ /workspace/harness/
COPY docker/scripts/ /workspace/scripts/
COPY firmware/ /workspace/firmware/
COPY firmware/ /workspace/firmware_seed/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# Prebuilt: the trusted n7, and Zephyr's cache of compiler probes, which saves a graded run most of
# its configure time. No object code of the station is kept.
RUN west build -p always -b stm32f4_disco -d /tmp/n7 /workspace/harness/n7 -- \
        -DUSER_CACHE_DIR=/workspace/harness/zcache \
    && cp /tmp/n7/zephyr/zephyr.elf /workspace/harness/n7.elf \
    && west build -p always -b stm32f4_disco -d /tmp/station /workspace/firmware -- \
        -DUSER_CACHE_DIR=/workspace/harness/zcache \
    && rm -rf /tmp/n7 /tmp/station

# Everything belongs to root. The harness is closed to the participant's user (labkit.sandbox,
# uid 61234): it holds the generator, the host suite's expected values and a replay of the
# detector. The sandbox checks this before it runs anything.
RUN chmod +x /workspace/scripts/*.sh /workspace/harness/tools/*.sh /workspace/harness/tools/*.py \
    && chown -R root:root /workspace \
    && chmod -R go-w /workspace \
    && chmod -R go-rwx /workspace/harness

ENTRYPOINT ["/bin/bash"]
