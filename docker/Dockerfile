# The base image needs labkit 1.4.0 or later in /opt/labkit (sandbox and hostjudge), gcc and util-linux.
ARG BASE=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1
FROM ${BASE}

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}" \
    HOME=/tmp

# 1: you write control.c, 2: health.c, 3: fusion.c; the other two modules are given.
ARG QUAD_LEVEL=1
ENV QUAD_LEVEL=${QUAD_LEVEL}
LABEL underdeck.level=${QUAD_LEVEL}

RUN PYTHONPATH=/opt/labkit python3 -c "import labkit.sandbox, labkit.hostjudge" && command -v gcc unshare

WORKDIR /workspace
RUN mkdir -p firmware firmware_seed problem_seed scripts trusted output

# The grader: plant, limits, host suite, and its own copy of the application around the three
# modules. .dockerignore keeps the mutants, the red team and the native plant out of the image.
COPY trusted/ trusted/
COPY firmware/CMakeLists.txt firmware/prj.conf trusted/firmware/
COPY firmware/include/ trusted/firmware/include/
COPY firmware/src/hub.c firmware/src/motors.c trusted/firmware/src/

COPY docker/scripts/entrypoint.sh docker/scripts/make_level.sh scripts/
COPY firmware/ firmware/
COPY ide/problem/ /tmp/problem/
COPY reference/firmware/src/ /tmp/reference/

# Everything of the grader's is root's alone: participant code runs as another user (evaluate.py).
RUN scripts/make_level.sh "${QUAD_LEVEL}" firmware /tmp/reference \
    && cp -r firmware/. firmware_seed/ \
    && cp "/tmp/problem/problem-l${QUAD_LEVEL}.md" problem_seed/problem.md \
    && rm -rf /tmp/problem /tmp/reference scripts/make_level.sh \
    && chmod +x scripts/entrypoint.sh \
    && chown -R root:root /workspace \
    && chmod -R go-w /workspace \
    && chmod -R go-rwx trusted

# No USER line: the platform unpacks the firmware into /workspace/firmware as root, and the
# grader needs root to run participant code as somebody else.
ENTRYPOINT ["/bin/bash"]
