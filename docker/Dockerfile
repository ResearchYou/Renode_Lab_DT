# The grading image. One image can grade all levels (LAB_LEVEL in the environment); the build
# argument chooses which level's starter and statement participants get:
#
#   docker build -f docker/Dockerfile .                          level 3
#   docker build -f docker/Dockerfile --build-arg LAB_LEVEL=2 .  level 2 (2.1 of the course)
#   docker build -f docker/Dockerfile --build-arg LAB_LEVEL=4 .  level 4
#
# Renode 1.16.1 with its SVD files, arm-none-eabi-gcc and labkit 1.6.0 come from the base.
FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0 AS seeds
ARG LAB_LEVEL=3
# Each starter solves the level below: it must not be in the layers of that image.
COPY firmware-l2/ /all/firmware2/
COPY firmware/ /all/firmware3/
COPY firmware-l4/ /all/firmware4/
COPY ide/problem-l2/ /all/problem2/
COPY ide/problem/ /all/problem3/
COPY ide/problem-l4/ /all/problem4/
RUN mkdir /seeds && cp -R "/all/firmware$LAB_LEVEL" /seeds/firmware \
    && cp -R "/all/problem$LAB_LEVEL" /seeds/problem

FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0

ARG LAB_LEVEL=3
ENV LAB_LEVEL=${LAB_LEVEL}

# Stop the build here if the base lacks something the grader needs.
RUN python3 -c "from labkit.sandbox import Manifest, Sandbox; from labkit import Results, completion; from labkit.resc import run_renode; Results.window, Results.firmware" \
    && arm-none-eabi-gcc --version >/dev/null && setpriv --version >/dev/null \
    && test -d /opt/renode/platforms

WORKDIR /workspace

COPY docker/scripts/entrypoint.sh /workspace/scripts/entrypoint.sh
COPY harness/ /workspace/harness/
COPY --from=seeds /seeds/firmware/ /workspace/firmware_seed/
COPY --from=seeds /seeds/problem/ /workspace/problem_seed/

# firmware is what a run grades and what the IDE edits; firmware_seed and problem_seed are the
# pristine copies participant workspaces are made from. The harness is root's alone: the
# participant's build can neither read nor change it (labkit.sandbox checks that in every run).
RUN cp -R /workspace/firmware_seed /workspace/firmware && mkdir -p /workspace/output \
    && chown -R root:root /workspace && chmod -R go-w /workspace \
    && chmod -R go-rwx /workspace/harness \
    && chmod 0755 /workspace/output /workspace/scripts/entrypoint.sh \
    && chmod 0777 /workspace/firmware

ENTRYPOINT ["/bin/bash"]
