# The UndaVerde scenario image, one per level: --build-arg LAB_LEVEL=1 (default), 2 or 3.
# The pick stage keeps the other levels' starters out of the image's layers (the starter of a
# level is the solution of the level below).  No reference tree and no mutant is copied.
ARG BASE=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.12.0

FROM ${BASE} AS pick
ARG LAB_LEVEL=1
COPY firmware/ /pick/1/
COPY levels/2/firmware/ /pick/2/
COPY levels/3/firmware/ /pick/3/
COPY ide/problem/problem.md /statements/1.md
COPY levels/2/problem/problem.md /statements/2.md
COPY levels/3/problem/problem.md /statements/3.md
RUN cp -a /pick/${LAB_LEVEL} /level && find /level -name __pycache__ -prune -exec rm -rf {} + \
    && mkdir /statement && cp /statements/${LAB_LEVEL}.md /statement/problem.md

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
        harness/level harness/trusted/tools harness/trusted/model harness/trusted/native \
        harness/trusted/renode

COPY trusted/tools/grade.py trusted/tools/table.py trusted/tools/tickwatch.py trusted/tools/gen_resc.py trusted/tools/logparse.py \
     harness/trusted/tools/
COPY trusted/model/corridor.py harness/trusted/model/
COPY trusted/native/suite.py trusted/native/frame_cases.py trusted/native/driver.c harness/trusted/native/
COPY trusted/renode/SignalHead.cs trusted/renode/CentreModel.cs harness/trusted/renode/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY --from=pick /statement/ problem_seed/
COPY --from=pick /level/ harness/level/firmware/

# The given files are the level's starter tree's; the student's files are src/seq.c, src/plan.c,
# src/control.c and from level 2 src/frame.c.  The harness is root's alone: Renode runs as root, the participant's user
# cannot open it.
RUN echo "${LAB_LEVEL}" > harness/level/LEVEL \
    && find harness -name __pycache__ -prune -exec rm -rf {} + \
    && cp -r harness/level/firmware/. firmware_seed/ \
    && cp -r firmware_seed/. firmware/ \
    && cp -r problem_seed/. problem/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness

ENTRYPOINT ["/bin/bash"]
