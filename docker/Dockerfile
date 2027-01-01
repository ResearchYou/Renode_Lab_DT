# The TideMark scenario image, one per level: --build-arg LAB_LEVEL=1 (default) or 2.
# The pick stage keeps the other level's starter out of the image's layers (the level 2
# starter is the level 1 solution).  No reference tree and no mutant is copied.
ARG BASE=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.12.0

FROM ${BASE} AS pick
ARG LAB_LEVEL=1
COPY firmware/ /pick/1/
COPY levels/2/firmware/ /pick/2/
COPY ide/problem/ /statement/
COPY levels/2/problem/problem.md /problem-l2.md
RUN cp -a /pick/${LAB_LEVEL} /level && find /level -name __pycache__ -prune -exec rm -rf {} + \
    && if [ "${LAB_LEVEL}" = 2 ]; then cp /problem-l2.md /statement/problem.md; fi

FROM ${BASE}
ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with; gcc is
# for the host suite of the participant's pure functions.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

ARG LAB_LEVEL=1
WORKDIR /workspace
RUN mkdir -p firmware problem output renode firmware_seed problem_seed scripts \
        harness/level harness/trusted/tools harness/trusted/native harness/trusted/renode

COPY trusted/tools/grade.py trusted/tools/table.py trusted/tools/checks.py \
     trusted/tools/logparse.py trusted/tools/plan.py trusted/tools/tm24.py \
     trusted/tools/gen_resc.py harness/trusted/tools/
COPY trusted/native/flight.py trusted/native/suite.py trusted/native/driver.c harness/trusted/native/
COPY trusted/renode/TM24.cs harness/trusted/renode/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY --from=pick /statement/ problem_seed/
COPY --from=pick /level/ harness/level/firmware/

# The given files of the level are the starter tree's; the student's file is src/tm24.c.
# The harness (the chip model's source among it) is root's alone: Renode runs as root and
# compiles TM24.cs, the participant's user cannot open it.
RUN echo "${LAB_LEVEL}" > harness/level/LEVEL \
    && cp -r harness/level/firmware/. firmware_seed/ \
    && cp -r firmware_seed/. firmware/ \
    && cp -r problem_seed/. problem/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness

ENTRYPOINT ["/bin/bash"]
