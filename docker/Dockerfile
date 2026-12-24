FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}" \
    HOME=/tmp

# Scenario level (ps-11): 1 = course lab, the three safety-logic modules (twohand.c, valvemon.c,
# crossmon.c) with the other five given; 2 = the full task, all eight modules. Baked into the
# image (ENV, LABEL, LEVEL.md) and read by the entrypoint and validator.
ARG PG_LEVEL=2
ENV PG_LEVEL=${PG_LEVEL}
LABEL pressguard.level=${PG_LEVEL}

# Platform layout: seeds, trusted harness outside the participant paths, scripts, output.
# The trusted trees, scripts and seeds are root-owned and not writable by others; the
# participant's channel application is /workspace/firmware and the pristine copy is
# /workspace/firmware_seed (contract section 3).
RUN mkdir -p /workspace/firmware /workspace/firmware_seed /workspace/problem_seed \
    /workspace/renode /workspace/scripts /workspace/trusted /workspace/output \
    && chmod 0755 /workspace/scripts

WORKDIR /workspace

# Contract section 3: the trusted harness (plant, net, HMI, fake channel, generators and
# validator) lives in /workspace/trusted, never under the participant's firmware, problem or
# renode paths. The reference solution is not copied into the image.
COPY trusted/ /workspace/trusted/
COPY docker/scripts/ /workspace/scripts/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# Seed /workspace/firmware and /workspace/firmware_seed from the participant starter.
# reference/ is not in the image.
COPY firmware/ /workspace/firmware/
COPY firmware/ /workspace/firmware_seed/
COPY firmware_l1/ /workspace/firmware_l1/

# Build the trusted firmware (plant, fake channel, network, HMI) once in the image so a run
# builds only the participant's channel firmware. west_prebuilt.py (WEST_PYTHON in the
# entrypoint) serves these ELFs for the trusted apps and calls the real west for ref_ch.
RUN set -e; mkdir -p /tmp/pg-build/apps /opt/pg-prebuilt; \
    cp -r /workspace/trusted/common /workspace/trusted/node_common /tmp/pg-build/apps/; \
    for app in plant fake_ch net hmi; do \
        cp -r "/workspace/trusted/$app" "/tmp/pg-build/apps/$app"; \
        west build -p always -b stm32f4_disco -d "/tmp/pg-build/out-$app" \
            "/tmp/pg-build/apps/$app" -- -DUSER_CACHE_DIR=/tmp/pg-zcache; \
        cp "/tmp/pg-build/out-$app/zephyr/zephyr.elf" "/opt/pg-prebuilt/$app.elf"; \
        rm -rf "/tmp/pg-build/out-$app" "/tmp/pg-build/apps/$app"; \
    done; \
    rm -rf /tmp/pg-build /tmp/pg-zcache

# Select the level's starter, statement and LEVEL.md marker (ps-11). Level 1's starter carries
# the five given modules; the three asked modules stay stubs. The temporary firmware_l1 copy is
# removed either way so the reference/given complete modules are not duplicated as a workspace.
RUN set -e; case "${PG_LEVEL}" in \
      1) rm -rf /workspace/firmware /workspace/firmware_seed \
             && mv /workspace/firmware_l1 /workspace/firmware \
             && cp -r /workspace/firmware /workspace/firmware_seed \
             && cp /workspace/problem_seed/problem-l1.md /workspace/problem_seed/problem.md \
             && rm -f /workspace/problem_seed/problem-l1.md \
             && printf '%s\n' 'This session runs level 1 (course lab): twohand.c, valvemon.c and crossmon.c. The five other modules are given complete. Graded: the three level-1 modules, their run checks and the no-regression baseline; the level-1 native suite tests only the three modules.' > /workspace/problem_seed/LEVEL.md ;; \
      2) rm -rf /workspace/firmware_l1 \
             && rm -f /workspace/problem_seed/problem-l1.md \
             && printf '%s\n' 'This session runs level 2 (full task): all eight modules of the channel firmware. All 15 checks are graded with the full native suite.' > /workspace/problem_seed/LEVEL.md ;; \
      *) echo "PG_LEVEL must be 1 or 2: ${PG_LEVEL}" >&2; exit 1 ;; \
    esac

# The image runs as root (no USER line), like every other scenario image, so the platform's
# firmware-unpack init container can extract the participant firmware into /workspace/firmware.
# Trusted trees, scripts and seeds are root-owned with no group or other write bit; the
# participant cannot edit the trusted harness, firmware seeds or problem seed.
RUN chmod +x /workspace/scripts/*.sh /workspace/trusted/tools/*.sh /workspace/trusted/tools/*.py \
    && chown -R root:root /workspace/trusted /workspace/scripts /workspace/firmware \
         /workspace/firmware_seed /workspace/problem_seed /workspace/renode \
         /workspace/output /opt/pg-prebuilt \
    && chmod -R go-w /workspace/trusted /workspace/scripts /workspace/firmware \
         /workspace/firmware_seed /workspace/problem_seed /workspace/renode \
    && mkdir -p /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase \
    && chmod 0777 /opt/zephyrproject/zephyr/.cache /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase

ENTRYPOINT ["/bin/bash"]
