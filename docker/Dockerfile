FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}" \
    HOME=/tmp

# Scenario level (1 = course lab: write control.c only, fusion.c and health.c given complete;
# 2 = full task: all three modules). Baked into the image (ENV, LABEL, LEVEL.md).
ARG QUAD_LEVEL=2
ENV QUAD_LEVEL=${QUAD_LEVEL}
LABEL underdeck.level=${QUAD_LEVEL}

# Platform layout: trusted harness outside the participant paths, scripts, output, seeds.
# Everything under /workspace is root-owned and not writable by group or others; the image
# has no reference/ tree.
RUN mkdir -p /workspace/firmware /workspace/firmware_seed /workspace/problem_seed \
    /workspace/renode /workspace/scripts /workspace/trusted /workspace/output \
    && chmod 0755 /workspace/scripts

WORKDIR /workspace

COPY trusted/ /workspace/trusted/
COPY docker/scripts/ /workspace/scripts/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/
COPY reference/firmware/src/fusion.c /tmp/given/fusion.c
COPY reference/firmware/src/health.c /tmp/given/health.c

# Seed /workspace/firmware and /workspace/firmware_seed from the participant starter.
# reference/ is not in the image.
COPY firmware/ /workspace/firmware/
COPY firmware/ /workspace/firmware_seed/

# Select the level's starter and statement: level 1 installs the complete reference
# fusion.c and health.c as the given modules and leaves only control.c as the exercise.
RUN set -e; case "${QUAD_LEVEL}" in \
      1) cp /tmp/given/fusion.c /workspace/firmware/src/fusion.c \
             && cp /tmp/given/fusion.c /workspace/firmware_seed/src/fusion.c \
             && cp /tmp/given/health.c /workspace/firmware/src/health.c \
             && cp /tmp/given/health.c /workspace/firmware_seed/src/health.c \
             && cp /workspace/problem_seed/problem-l1.md /workspace/problem_seed/problem.md \
             && rm -f /workspace/problem_seed/problem-l1.md \
             && printf '%s\n' 'This session runs level 1 (course lab): you write firmware/src/control.c only. fusion.c and health.c are given complete; read them. All 14 checks are graded; the checks the starter already passes are your no-regression baseline (build, arm-discipline, rate-limits, actuator-smoothness).' > /workspace/problem_seed/LEVEL.md ;; \
      2) rm -f /workspace/problem_seed/problem-l1.md \
             && printf '%s\n' 'This session runs level 2 (full task): you write firmware/src/fusion.c, firmware/src/control.c and firmware/src/health.c. All 14 checks are graded; the checks the starter already passes are your no-regression baseline (build, arm-discipline, rate-limits, actuator-smoothness).' > /workspace/problem_seed/LEVEL.md ;; \
      *) echo "QUAD_LEVEL must be 1 or 2" >&2; exit 1 ;; \
    esac \
    && rm -rf /tmp/given

RUN chmod +x /workspace/scripts/entrypoint.sh \
        /workspace/trusted/tools/*.sh /workspace/trusted/tools/*.py \
        /workspace/trusted/native/run_native.sh \
    && chown -R root:root /workspace \
    && chmod -R go-w /workspace

# No USER line: scenario images run as root so the platform's firmware upload can unpack
# into /workspace/firmware.
ENTRYPOINT ["/bin/bash"]
