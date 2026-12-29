FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# setpriv and unshare (util-linux) are what labkit.sandbox starts participant code with; gcc is for the
# host suite.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

# The starter of level 2 is the solution of level 1, so a level 1 image must not hold it: only the files of the
# chosen level are copied.
ARG LEVEL=1
WORKDIR /workspace
RUN mkdir -p firmware output renode firmware_seed problem_seed scripts harness
COPY trusted/ harness/
COPY levels/${LEVEL}/ harness/level/
COPY docker/scripts/entrypoint.sh scripts/
COPY renode/README.md renode/README.md
COPY firmware/ firmware_seed/
COPY ide/problem/ problem_seed/
RUN if [ -d harness/level/firmware ]; then \
        rm -rf firmware_seed problem_seed \
        && mv harness/level/firmware firmware_seed && mv harness/level/problem problem_seed; \
    fi \
    && cp -r firmware_seed/. firmware/ \
    && chmod +x scripts/*.sh \
    && chown -R root:root harness scripts output \
    && chmod -R go-w scripts output \
    && chmod -R go-rwx harness

# The codec model is compiled by Renode when a run starts. Compile it once here, so that a mistake in it
# stops this build and not somebody's run.
RUN cd /tmp && renode --disable-xwt --console -e "include @/workspace/harness/model/GaraCodec.cs; mach create; machine LoadPlatformDescriptionFromString \"c: Miscellaneous.GaraCodec @ sysbus 0x50000000\"; echo \"GARACODEC-OK\"; quit" > /tmp/compile.log 2>&1 < /dev/null; \
    cat /tmp/compile.log; grep -q 'GARACODEC-OK' /tmp/compile.log && ! grep -qiE 'error|exception' /tmp/compile.log && rm -rf /tmp/compile.log /workspace/harness/model/__pycache__

# SPIKE: the kit of dev/kit-pace-marks (f846d762) over the base image's kit.
COPY spike-kit/labkit/ /opt/labkit/labkit/

ENTRYPOINT ["/bin/bash"]
