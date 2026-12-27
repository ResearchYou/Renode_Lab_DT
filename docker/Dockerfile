# The UndaVerde scenario image, level 1 (LAB_LEVEL=1; level 2 is not built yet).  No reference
# tree and no mutant is copied.
ARG BASE=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.1

FROM ${BASE}
ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with; gcc is
# for the host suite of the participant's pure functions.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

ARG LAB_LEVEL=1
RUN test "${LAB_LEVEL}" = 1 || { echo "UndaVerde has level 1 only" >&2; exit 1; }
WORKDIR /workspace
RUN mkdir -p firmware problem output renode firmware_seed problem_seed scripts \
        harness/level/firmware harness/trusted/tools harness/trusted/model harness/trusted/native \
        harness/trusted/renode

COPY trusted/tools/grade.py trusted/tools/table.py trusted/tools/tickwatch.py trusted/tools/gen_resc.py trusted/tools/logparse.py \
     harness/trusted/tools/
COPY trusted/model/corridor.py harness/trusted/model/
COPY trusted/native/suite.py trusted/native/driver.c harness/trusted/native/
COPY trusted/renode/SignalHead.cs harness/trusted/renode/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY ide/problem/problem.md problem_seed/
COPY firmware/ harness/level/firmware/

# The given files are the starter tree's; the student's files are src/seq.c, src/plan.c and
# src/control.c.  The harness is root's alone: Renode runs as root, the participant's user
# cannot open it.
RUN find harness -name __pycache__ -prune -exec rm -rf {} + \
    && cp -r harness/level/firmware/. firmware_seed/ \
    && cp -r firmware_seed/. firmware/ \
    && cp -r problem_seed/. problem/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness

ENTRYPOINT ["/bin/bash"]
