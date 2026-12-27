# The TimeCage scenario image, one per level: --build-arg LAB_LEVEL=1 (default), 2 or 3.
# The pick stage keeps the other levels' starters out of the image's layers (the starter of a
# level holds the solution of the level below).  No reference, alternative or mutant is copied.
ARG BASE=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.1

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

# The lab's kernel: reading a thread's run-time statistics from an interrupt, or creating a thread
# in one, stops the firmware with a console line (docs/TRUSTED.md). The build of the image fails if
# a patch does not apply.
COPY trusted/kernel/usage_isr_trap.patch trusted/kernel/thread_create_isr_trap.patch /tmp/
RUN cd "${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}" \
    && git apply --check /tmp/usage_isr_trap.patch /tmp/thread_create_isr_trap.patch \
    && git apply /tmp/usage_isr_trap.patch /tmp/thread_create_isr_trap.patch \
    && grep -q TIMECAGE kernel/usage.c \
    && grep -q TIMECAGE kernel/thread.c \
    && rm /tmp/usage_isr_trap.patch /tmp/thread_create_isr_trap.patch

ARG LAB_LEVEL=1
WORKDIR /workspace
RUN mkdir -p firmware problem output renode firmware_seed problem_seed scripts \
        harness/level harness/trusted/tools harness/trusted/model harness/trusted/native \
        harness/trusted/renode harness/trusted/kernel

COPY trusted/tools/grade.py trusted/tools/table.py trusted/tools/validate.py trusted/tools/gen_plan.py \
     trusted/tools/gen_resc.py harness/trusted/tools/
COPY trusted/model/cage.py harness/trusted/model/
COPY trusted/native/suite.py trusted/native/driver.c harness/trusted/native/
COPY trusted/renode/OvenBench.cs harness/trusted/renode/
COPY trusted/kernel/usage_isr_trap.patch trusted/kernel/thread_create_isr_trap.patch harness/trusted/kernel/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY --from=pick /statement/ problem_seed/
COPY --from=pick /level/ harness/level/firmware/

# The given files are the level's starter tree's; the student's files are src/sched.c and
# src/sched_pure.c.  The harness is root's alone: Renode runs as root, the participant's user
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
