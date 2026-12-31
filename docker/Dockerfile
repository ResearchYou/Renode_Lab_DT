# labkit 1.8.0 (labkit.sandbox, labkit.completion with `participants=`); a -kitX.Y.Z tag is never rebuilt.
FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.8.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}" \
    HOME=/tmp

# Scenario level, 1 to 4. Each level's starter is the previous level's solution with only that
# level's modules open (docs/INSTRUCTOR.md). Baked into the image (ENV, LABEL, LEVEL.md) and read
# by the entrypoint and the validator.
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
# renode paths. Neither the reference nor anything that quotes it is in the image: .dockerignore
# leaves out trusted/tests (mutation patches, attack trees) and trusted/tools/tests.
COPY trusted/ /workspace/trusted/
COPY docker/scripts/ /workspace/scripts/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# One starter per level; select_level.sh below keeps the chosen one as /workspace/firmware and
# /workspace/firmware_seed and deletes the others. reference/ is not in the image.
COPY firmware_l1/ /workspace/firmware_l1/
COPY firmware_l2/ /workspace/firmware_l2/
COPY firmware_l3/ /workspace/firmware_l3/
COPY firmware_l4/ /workspace/firmware_l4/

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

# The unit board is linked in every run, against the graded ELF; find out here that it can be.
RUN python3 -P /workspace/trusted/native/board.py

# Keep this level's starter and statement, write LEVEL.md, delete the other levels.
RUN bash /workspace/scripts/select_level.sh /workspace "${PG_LEVEL}" \
    && rm -f /workspace/scripts/select_level.sh

# The image runs as root (no USER line), like every other scenario image, so the platform's
# firmware-unpack init container can extract the participant firmware into /workspace/firmware.
# Trusted trees, scripts and seeds are root-owned with no group or other write bit. Participant
# code is built and run as another user (labkit.sandbox), which cannot read the harness (limits,
# stimulus, suite) or the prebuilt boards; participant.py checks that before every run.
RUN chmod +x /workspace/scripts/*.sh /workspace/trusted/tools/*.sh /workspace/trusted/tools/*.py \
    && chown -R root:root /workspace/trusted /workspace/scripts /workspace/firmware \
         /workspace/firmware_seed /workspace/problem_seed /workspace/renode \
         /workspace/output /opt/pg-prebuilt \
    && chmod -R go-w /workspace/trusted /workspace/scripts /workspace/firmware \
         /workspace/firmware_seed /workspace/problem_seed /workspace/renode \
    && chmod -R go-rwx /workspace/trusted /opt/pg-prebuilt

ENTRYPOINT ["/bin/bash"]
