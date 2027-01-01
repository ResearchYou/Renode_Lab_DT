# The base image needs labkit 1.10.0 or later in /opt/labkit (sandbox, hostjudge, completion, pace marks), gcc and util-linux.
ARG BASE=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0
FROM ${BASE}

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}" \
    HOME=/tmp

# 1: you write control.c, 2: health.c, 3: fusion.c; the other two modules are given.
ARG QUAD_LEVEL=1
ENV QUAD_LEVEL=${QUAD_LEVEL}
LABEL underdeck.level=${QUAD_LEVEL}

RUN PYTHONPATH=/opt/labkit python3 -c "import labkit.sandbox, labkit.hostjudge, labkit.completion" && command -v gcc unshare

WORKDIR /workspace
RUN mkdir -p firmware firmware_seed problem_seed scripts trusted output

# The grader: plant, limits, host suite, and its own copy of the application around the three
# modules. .dockerignore keeps the mutants, the red team and the native plant out of the image.
COPY trusted/ trusted/
COPY firmware/CMakeLists.txt firmware/prj.conf trusted/firmware/
COPY firmware/include/ trusted/firmware/include/
COPY firmware/src/hub.c firmware/src/motors.c trusted/firmware/src/

COPY docker/scripts/entrypoint.sh scripts/
COPY firmware/ firmware/
COPY ide/problem/ /tmp/problem/
COPY reference/firmware/src/fusion.c /tmp/reference/fusion.c
COPY reference/firmware/src/control.c /tmp/reference/control.c
COPY reference/firmware/src/health.c /tmp/reference/health.c

# Everything of the grader's is root's alone: participant code runs as another user (evaluate.py).
# The level's two given modules replace their stubs; mutants.py reads these lines for the host tests. Levels 1 and 3 are
# given a health.c without the jump detector, and a sample suite without its two checks.
RUN case "${QUAD_LEVEL}" in \
        1) cp /tmp/reference/fusion.c /workspace/firmware/src/fusion.c \
           && cp /tmp/reference/health.c /workspace/firmware/src/health.c \
           && sed -i '/\/\* jump check: begin \*\//,/\/\* jump check: end \*\//d' /workspace/firmware/src/health.c /workspace/firmware/tests/test_sample.c ;; \
        2) cp /tmp/reference/fusion.c /workspace/firmware/src/fusion.c \
           && cp /tmp/reference/control.c /workspace/firmware/src/control.c ;; \
        3) cp /tmp/reference/control.c /workspace/firmware/src/control.c \
           && cp /tmp/reference/health.c /workspace/firmware/src/health.c \
           && sed -i '/\/\* jump check: begin \*\//,/\/\* jump check: end \*\//d' /workspace/firmware/src/health.c /workspace/firmware/tests/test_sample.c ;; \
        *) echo "QUAD_LEVEL must be 1, 2 or 3" >&2; exit 1 ;; \
    esac \
    && cp -r firmware/. firmware_seed/ \
    && cp "/tmp/problem/problem-l${QUAD_LEVEL}.md" problem_seed/problem.md \
    && rm -rf /tmp/problem /tmp/reference \
    && chmod +x scripts/entrypoint.sh \
    && chown -R root:root /workspace \
    && chmod -R go-w /workspace \
    && chmod -R go-rwx trusted

# No USER line: the platform unpacks the firmware into /workspace/firmware as root, and the
# grader needs root to run participant code as somebody else.
ENTRYPOINT ["/bin/bash"]
