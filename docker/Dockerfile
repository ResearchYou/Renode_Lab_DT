FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.5.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with; gcc is for the
# host suite.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

# LEVEL=1 is the only level built so far (docs/SCENARIO.md has the design of level 2).
ARG LEVEL=1
WORKDIR /workspace
RUN mkdir -p firmware output renode firmware_seed problem_seed scripts harness
COPY trusted/ harness/
COPY levels/${LEVEL}/ harness/level/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY firmware/ firmware_seed/
COPY ide/problem/ problem_seed/
RUN cp -r firmware_seed/. firmware/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness

# The codec model is compiled by Renode when a run starts. Compile it once here, so that a mistake in it
# stops this build and not somebody's run.
RUN cd /tmp && renode --disable-xwt --console -e "include @/workspace/harness/model/GaraCodec.cs; mach create; machine LoadPlatformDescriptionFromString \"c: Miscellaneous.GaraCodec @ sysbus 0x50000000\"; echo \"GARACODEC-OK\"; quit" > /tmp/compile.log 2>&1 < /dev/null; \
    cat /tmp/compile.log; grep -q 'GARACODEC-OK' /tmp/compile.log && ! grep -qiE 'error|exception' /tmp/compile.log && rm -rf /tmp/compile.log /workspace/harness/model/__pycache__

ENTRYPOINT ["/bin/bash"]
