FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Scenario level (1 = course lab, B1 only; 2 = hackathon, B1-B3). It is the default of the
# starter build and of the bus-controller plan (trusted/bc/Kconfig, firmware/Kconfig); the
# entrypoint passes it on both west command lines as well.
ARG HALO_LEVEL=2
ENV HALO_LEVEL=${HALO_LEVEL}

# Platform layout (contract section 3): seeds, the trusted harness outside the participant
# paths, scripts, output. Only /workspace/output and /tmp are writable for uid 65534.
RUN mkdir -p /workspace/firmware /workspace/output /workspace/renode \
    /workspace/firmware_seed /workspace/problem_seed /workspace/scripts /workspace/harness \
    && chmod 0755 /workspace/harness /workspace/scripts

WORKDIR /workspace

# The harness is trusted/ minus reference/: the reference solution never enters the image.
COPY trusted/bc/ /workspace/harness/bc/
COPY trusted/common/ /workspace/harness/common/
COPY trusted/fakefc/ /workspace/harness/fakefc/
COPY trusted/tools/ /workspace/harness/tools/
COPY trusted/run_bc.sh /workspace/harness/run_bc.sh
COPY trusted/harness/ /workspace/harness/harness/
COPY docker/scripts/ /workspace/scripts/
COPY firmware/ /workspace/firmware_seed/
COPY firmware/ /workspace/firmware/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# setpriv (util-linux) runs participant code as uid 65534; pkill/pgrep (procps) clean up.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps \
    && rm -rf /var/lib/apt/lists/* \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/run_bc.sh /workspace/harness/tools/*.sh \
       /workspace/harness/tools/*.py /workspace/harness/harness/*.sh /workspace/harness/harness/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/output \
       /workspace/firmware_seed /workspace/problem_seed /workspace/renode \
    && chmod -R go-w /workspace/harness /workspace/scripts /workspace/firmware_seed \
       /workspace/problem_seed /workspace/renode \
    && chown -R 65534:65534 /workspace/firmware \
    && mkdir -p /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase \
    && chmod 0777 /opt/zephyrproject/zephyr/.cache /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase

ENTRYPOINT ["/bin/bash"]