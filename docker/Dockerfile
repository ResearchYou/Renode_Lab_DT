# --build-arg LAB_LEVEL=1 is the course level (TODOs 5-7), 2 the whole BMU (TODOs 1-8). The
# reference is read in the stage below only; it is in no layer of the image.
ARG LAB_LEVEL=2
FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1 AS starter
ARG LAB_LEVEL
COPY firmware/ /starter/firmware/
COPY reference/ /starter/reference/
RUN python3 /starter/reference/tools/make_level.py "${LAB_LEVEL}" \
    /starter/firmware /starter/reference/firmware /starter/out

FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1
ARG LAB_LEVEL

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
# not copied into the image, nor are the files .dockerignore names. The participant's build runs
# as uid 65534, so nothing in the harness may be readable for others: it holds the fault times and
# the thresholds.
COPY trusted/ /workspace/harness/
COPY docker/scripts/ /workspace/scripts/
COPY --from=starter /starter/out/ /workspace/firmware_seed/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# Participant code runs as uid 65534 (python3 drops privileges in run_bms.sh); no apt installs
# are needed because the base image has python3, coreutils timeout and /usr/bin/time.
RUN printf '%s\n' "${LAB_LEVEL}" > /workspace/harness/level \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/tools/*.sh /workspace/harness/tools/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/output \
    && chmod -R go-w /workspace/scripts /workspace/firmware_seed \
    && chmod -R go-rwx /workspace/harness \
    && mkdir -p /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase \
    && chmod 0777 /opt/zephyrproject/zephyr/.cache /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase

ENTRYPOINT ["/bin/bash"]
