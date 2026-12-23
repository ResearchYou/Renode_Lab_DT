FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Platform layout: seeds, trusted harness outside the participant paths, scripts, output.
# Every directory the trusted side writes is root-owned and not writable by 65534; only
# /workspace/output and /tmp are writable for participants (contract section 3).
RUN mkdir -p /workspace/firmware /workspace/output /workspace/renode \
    /workspace/firmware_seed /workspace/problem_seed /workspace/scripts \
    /workspace/harness \
    && chmod 0755 /workspace/harness /workspace/scripts

WORKDIR /workspace

# Contract section 3: the harness (trusted nodes, pack model, tools) lives in /workspace/harness,
# never under the participant's firmware, problem or renode paths. The reference solution is
# not copied into the image.
COPY trusted/ /workspace/harness/
COPY docker/scripts/ /workspace/scripts/
COPY firmware/ /workspace/firmware_seed/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# setpriv (util-linux) runs participant code as uid 65534; pkill/pgrep (procps) clean up.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps \
    && rm -rf /var/lib/apt/lists/* \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/tools/*.sh /workspace/harness/tools/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/output \
    && chmod -R go-w /workspace/harness /workspace/scripts /workspace/firmware_seed \
    && mkdir -p /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase \
    && chmod 0777 /opt/zephyrproject/zephyr/.cache /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase

ENTRYPOINT ["/bin/bash"]
