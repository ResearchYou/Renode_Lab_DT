FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Platform layout: seeds, trusted harness outside the participant paths, scripts, output.
# Participant code runs only inside labkit.sandbox (trusted/tools/build_plc.py), as a user that can
# write its scratch directory and nothing here.
RUN mkdir -p /workspace/firmware /workspace/output /workspace/renode \
    /workspace/firmware_seed /workspace/problem_seed /workspace/scripts \
    /workspace/harness \
    && chmod 0755 /workspace/harness /workspace/scripts

WORKDIR /workspace

# Contract section 3: the harness (trusted nodes, plant model, tools) lives in /workspace/harness,
# never under the participant's firmware, problem or renode paths. The mutants quote the reference
# and stay out of the image (.dockerignore); the last RUN closes the harness to every other user.
COPY trusted/ /workspace/harness/
COPY docker/scripts/ /workspace/scripts/
COPY firmware/ /workspace/firmware_seed/
# Also populate the default /workspace/firmware with the starter, so a run without --firmware
# (and the platform mount falling back) has the same starter tree to build and test.
COPY firmware/ /workspace/firmware/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/README.md /workspace/renode/README.md

# LEVEL=1: the participant writes the control functions. LEVEL=2: these are given and the
# participant writes the bus master (levels/2 replaces files of the starter and the statement).
# Only the chosen level's directory is copied, so a level 1 image does not hold its own solution.
ARG LEVEL=1
COPY levels/${LEVEL}/ /workspace/harness/level/
RUN if [ -d /workspace/harness/level/firmware ]; then \
        cp -r /workspace/harness/level/firmware/. /workspace/firmware_seed/ \
        && cp -r /workspace/harness/level/firmware/. /workspace/firmware/ \
        && cp -r /workspace/harness/level/problem/. /workspace/problem_seed/; \
    fi

# The trusted field node is the same in every run: built here once, and run_plc.sh takes it only if
# sources, toolchain and options are still the ones recorded. It lies in the harness, out of sight.
RUN west build -p always -b stm32f4_disco -d /tmp/node /workspace/harness/field_node -- -DUSER_CACHE_DIR=/tmp/zcache \
    && PYTHONPATH=/opt/labkit python3 -P -m labkit.prebuilt save /workspace/harness/prebuilt field_node \
        --elf /tmp/node/zephyr/zephyr.elf --source /workspace/harness/field_node --source /workspace/harness/common \
        --define BOARD=stm32f4_disco \
    && rm -rf /tmp/node /tmp/zcache

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps \
    && rm -rf /var/lib/apt/lists/* \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/tools/*.sh /workspace/harness/tools/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/output \
    && chmod -R go-w /workspace/scripts /workspace/output \
    && chmod -R go-rwx /workspace/harness

ENTRYPOINT ["/bin/bash"]