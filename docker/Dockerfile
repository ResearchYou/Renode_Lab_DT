# The SteadyCut scenario image, one per level: --build-arg LAB_LEVEL=1 (default) or 2.
# The pick stage keeps the other level's starter out of the image's layers (the starter of
# level 2 holds a solution of level 1).  No reference, alternative or wrong firmware is copied.
ARG BASE=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.1

FROM ${BASE} AS pick
ARG LAB_LEVEL=1
COPY firmware/ /pick/1/
COPY levels/2/firmware/ /pick/2/
COPY ide/problem/problem.md /statements/1.md
COPY levels/2/problem/problem.md /statements/2.md
RUN cp -a /pick/${LAB_LEVEL} /level && find /level -name __pycache__ -prune -exec rm -rf {} + \
    && mkdir /statement && cp /statements/${LAB_LEVEL}.md /statement/problem.md

FROM ${BASE}
ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with; gcc is
# for the host suite of the pure functions.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

# The factory's labkit at the commit trusted/labkit/SOURCE names, in place of the base image's.
RUN rm -rf /opt/labkit/labkit
COPY trusted/labkit/labkit /opt/labkit/labkit

ARG LAB_LEVEL=1
WORKDIR /workspace
RUN mkdir -p firmware problem output renode firmware_seed problem_seed scripts \
        harness/level harness/trusted/tools harness/trusted/model harness/trusted/native harness/trusted/renode

COPY trusted/tools/grade.py trusted/tools/table.py trusted/tools/judge.py trusted/tools/gen_plan.py \
     trusted/tools/gen_resc.py harness/trusted/tools/
COPY trusted/model/motor.py harness/trusted/model/
COPY trusted/native/suite.py trusted/native/driver.c harness/trusted/native/
COPY trusted/renode/MotorPlant.cs harness/trusted/renode/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY --from=pick /statement/ problem_seed/
COPY --from=pick /level/ harness/level/firmware/

# The given files are the level's starter tree's; the student's files are src/sc_pure.c and
# src/steadycut.c.  The harness is root's alone: Renode runs as root, the participant's user
# cannot open it (motor.py holds the model of a whole run).
RUN echo "${LAB_LEVEL}" > harness/level/LEVEL \
    && find harness /opt/labkit -name __pycache__ -prune -exec rm -rf {} + \
    && cp -r harness/level/firmware/. firmware_seed/ \
    && cp -r firmware_seed/. firmware/ \
    && cp -r problem_seed/. problem/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness

ENTRYPOINT ["/bin/bash"]