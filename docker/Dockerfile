FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.8.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with; gcc is
# for the host suite (the base image has gcc; util-linux and procps are not guaranteed there).
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

# LEVEL=1: the level 1 starter and statement. LEVEL=2: the level 2 starter (the level 1 reference
# with TODO(level 2) lines, so level 1's image must not hold it) and the level 2 statement. The
# harness stays root-only; the participant sees only the chosen level's starter and statement.
ARG LEVEL=1
WORKDIR /workspace
RUN mkdir -p firmware output renode firmware_seed problem_seed scripts harness
COPY trusted/tools/ harness/tools/
COPY trusted/model/ harness/model/
COPY trusted/native/ harness/native/
COPY trusted/renode/ harness/renode/
COPY levels/${LEVEL}/ harness/level/
COPY docker/scripts/entrypoint.sh scripts/
COPY ide/problem/ problem_seed/
COPY firmware/ firmware_seed/
COPY firmware/ harness/given/
COPY renode/ renode/
RUN rm -f harness/tools/stage.sh harness/tools/run_cluster.sh harness/tools/typed_lines.py \
          harness/tools/flown_margins.py \
    && rm -rf harness/given/tests \
    && rm -f harness/given/src/cl_pure.c harness/given/src/cl_flash.c \
             harness/given/src/cl_flash.h harness/given/src/cl_ftl.c \
    && if [ -d harness/level/firmware ]; then cp -r harness/level/firmware/. firmware_seed/; fi \
    && if [ -d harness/level/problem ]; then rm -rf problem_seed && mv harness/level/problem problem_seed; fi \
    && cp -r firmware_seed/. firmware/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output firmware firmware_seed problem_seed renode \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness

# Renode compiles the bench when a run starts. Compile it once here, so that a mistake in it
# stops this build and not somebody's run.
RUN cd /tmp && renode --disable-xwt --console -e "include @/workspace/harness/renode/CargoBench.cs; mach create; machine LoadPlatformDescriptionFromString \"bench: Miscellaneous.CargoBench @ sysbus 0x50000000\"; echo \"CARGOBENCH-OK\"; quit" > /tmp/compile.log 2>&1 < /dev/null; \
    cat /tmp/compile.log; grep -q 'CARGOBENCH-OK' /tmp/compile.log && ! grep -qiE 'error|exception' /tmp/compile.log && rm /tmp/compile.log

ENTRYPOINT ["/bin/bash"]
