FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Platform layout: seeds, trusted harness outside the participant paths, scripts, output.
# The trusted trees, scripts and seeds are root-owned and not writable by others; the
# participant's station is /workspace/firmware and the pristine copy is
# /workspace/firmware_seed (contract section 3).
RUN mkdir -p /workspace/firmware /workspace/firmware_seed /workspace/problem_seed \
    /workspace/renode /workspace/scripts /workspace/harness /workspace/output \
    && chmod 0755 /workspace/harness /workspace/scripts

WORKDIR /workspace

# Contract section 3: the trusted harness (network controller, generator, tools, labkit
# results writer) lives in /workspace/harness, never under the participant's firmware,
# problem or renode paths. The reference solution is not copied into the image.
COPY trusted/ /workspace/harness/
COPY docker/scripts/ /workspace/scripts/
COPY firmware/ /workspace/firmware/
COPY firmware/ /workspace/firmware_seed/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# Prebuild the trusted n7 controller and the Zephyr kernel/library cache for the station
# project (the fixed work path matches the harness) so a graded run only configures and
# rebuilds the participant's app sources. Neither is reference station code.
RUN mkdir -p /tmp/qn-harness/apps \
    && cp -r /workspace/firmware /tmp/qn-harness/apps/station \
    && west build -p always -b stm32f4_disco -d /opt/qn-n7-build /workspace/harness/n7 -- -DUSER_CACHE_DIR=/tmp/qn-zcache \
    && cp -a /opt/qn-n7-build/zephyr/zephyr.elf /workspace/harness/n7.elf \
    && rm -rf /opt/qn-n7-build \
    && west build -p always -b stm32f4_disco -d /tmp/qn-harness/apps/station/build /tmp/qn-harness/apps/station -- -DUSER_CACHE_DIR=/tmp/qn-zcache \
    && cp -a /tmp/qn-harness/apps/station/build /workspace/harness/station-build \
    && rm -rf /tmp/qn-harness /tmp/qn-zcache

# setpriv (util-linux) runs the participant's build as uid 65534; pkill and pgrep (procps) stop
# what it leaves behind. The harness itself is closed to that uid: it holds the generator, the
# replay of the detector and a scripted station.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps \
    && rm -rf /var/lib/apt/lists/* \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/tools/*.sh /workspace/harness/tools/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/firmware \
        /workspace/firmware_seed /workspace/problem_seed /workspace/renode /workspace/output \
    && chmod -R go-w /workspace/harness /workspace/scripts /workspace/firmware \
        /workspace/firmware_seed /workspace/problem_seed /workspace/renode \
    && chmod 0700 /workspace/harness \
    && mkdir -p /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase \
    && chmod 0777 /opt/zephyrproject/zephyr/.cache /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase

ENTRYPOINT ["/bin/bash"]
