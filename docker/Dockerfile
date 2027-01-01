# --build-arg LAB_LEVEL: 1 the decisions (TODOs 5-7), 2 the wire (TODOs 1-3), 3 the cycle (TODOs 4, 8); see
# reference/tools/make_level.py. The reference is read in the stage below only; it is in no layer of the image.
ARG LAB_LEVEL=1
FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0 AS starter
ARG LAB_LEVEL
COPY firmware/ /starter/firmware/
COPY reference/ /starter/reference/
RUN python3 /starter/reference/tools/make_level.py "${LAB_LEVEL}" \
    /starter/firmware /starter/reference/firmware /starter/out

FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Platform layout: seeds, trusted harness outside the participant paths, scripts, output.
# Every directory the trusted side writes is root-owned; the participant's code writes only in the
# scratch directory labkit.sandbox gives it.
RUN mkdir -p /workspace/firmware /workspace/output /workspace/renode \
    /workspace/firmware_seed /workspace/problem_seed /workspace/scripts \
    /workspace/harness \
    && chmod 0755 /workspace/harness /workspace/scripts

WORKDIR /workspace

# Contract section 3: the harness (trusted nodes, pack model, tools) lives in /workspace/harness,
# never under the participant's firmware, problem or renode paths. The reference solution is
# not copied into the image, nor are the files .dockerignore names. The participant's build runs
# as another user, so nothing in the harness may be readable for others: it holds the fault times
# and the thresholds, and labkit.sandbox refuses to start if it is.
COPY trusted/ /workspace/harness/
COPY docker/scripts/ /workspace/scripts/

# The CMUs and the PDU are built once, here; run_bms.sh takes them only if their sources and the toolchain are
# still these. No level goes in: this layer, and so the whole harness, is the same in the images of all levels.
RUN set -e; export ZEPHYR_BASE=/opt/zephyrproject/zephyr ZEPHYR_TOOLCHAIN_VARIANT=zephyr \
        ZEPHYR_SDK_INSTALL_DIR=/opt/zephyr-sdk PYTHONDONTWRITEBYTECODE=1; \
    for app in cmu pdu; do \
        west build -p always -b stm32f4_disco -d "/tmp/build/$app" "/workspace/harness/$app" -- -DUSER_CACHE_DIR=/tmp/build/zcache; \
        python3 -P -m labkit.prebuilt save /workspace/harness/prebuilt "$app" --elf "/tmp/build/$app/zephyr/zephyr.elf" \
            --source "/workspace/harness/$app" --source /workspace/harness/common --define BOARD=stm32f4_disco; \
    done; rm -rf /tmp/build

COPY --from=starter /starter/out/ /workspace/firmware_seed/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# No apt installs are needed because the base image has python3, coreutils timeout and /usr/bin/time.
ARG LAB_LEVEL
RUN printf '%s\n' "${LAB_LEVEL}" > /workspace/level \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/tools/*.sh /workspace/harness/tools/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/output \
    && chmod -R go-w /workspace/scripts /workspace/firmware_seed \
    && chmod -R go-rwx /workspace/harness

ENTRYPOINT ["/bin/bash"]
