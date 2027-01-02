FROM docker.io/library/ubuntu:24.04 AS toolchain

ARG RENODE_VERSION=1.16.1
ARG ZEPHYR_VERSION=v4.4.1

ENV DEBIAN_FRONTEND=noninteractive
ENV ZEPHYR_BASE=/opt/zephyrproject/zephyr
ENV ZEPHYR_TOOLCHAIN_VARIANT=zephyr
ENV ZEPHYR_SDK_INSTALL_DIR=/opt/zephyr-sdk
ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Ubuntu dependencies follow Zephyr's 24.04 host requirements. The runtime
# also keeps a native compiler for the fast protocol known-answer tests.
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    ca-certificates \
    ccache \
    cmake \
    curl \
    device-tree-compiler \
    file \
    gcc \
    gcc-multilib \
    g++-multilib \
    git \
    gperf \
    libmagic1 \
    make \
    ninja-build \
    python3 \
    python3-dev \
    python3-pip \
    python3-pytest \
    python3-setuptools \
    python3-venv \
    python3-wheel \
    wget \
    xz-utils \
    && rm -rf /var/lib/apt/lists/*

# Stable Renode release. The bundled nRF52840 model and BLEMedium are used
# directly; no community board fork is needed for this scenario.
RUN wget -q \
      "https://github.com/renode/renode/releases/download/v${RENODE_VERSION}/renode-${RENODE_VERSION}.linux-portable.tar.gz" \
      -O /tmp/renode.tar.gz \
    && mkdir -p /opt/renode \
    && tar xzf /tmp/renode.tar.gz -C /opt/renode --strip-components=1 \
    && rm /tmp/renode.tar.gz \
    && renode --version

# Pin a shallow Zephyr manifest checkout, then fetch only the three modules used
# by an nRF52840 BLE build. `west update --narrow` fetches the pinned revisions
# without every remote branch and tag. Base requirements are sufficient for
# building and for the SDK installer; test, flashing, and compliance packages
# would add hundreds of unrelated tools to the runtime image.
RUN python3 -m venv /opt/zephyr-venv \
    && pip install --no-cache-dir west \
    && mkdir -p /opt/zephyrproject \
    && git clone --depth 1 --branch "${ZEPHYR_VERSION}" \
         https://github.com/zephyrproject-rtos/zephyr \
         /opt/zephyrproject/zephyr \
    && west init -l /opt/zephyrproject/zephyr \
    && cd /opt/zephyrproject \
    && west update --narrow cmsis cmsis_6 hal_nordic \
    && west zephyr-export \
    && pip install --no-cache-dir \
         -r /opt/zephyrproject/zephyr/scripts/requirements-base.txt \
    && cd /opt/zephyrproject/zephyr \
    && west sdk install --install-dir /opt/zephyr-sdk \
         --gnu-toolchains arm-zephyr-eabi

FROM toolchain AS gateway-protocol-builder

COPY reference/firmware/ghost_protocol.c /tmp/gateway-protocol/ghost_protocol.c
COPY reference/firmware/include/ghost_protocol.h /tmp/gateway-protocol/include/ghost_protocol.h
RUN /opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc \
        -std=c17 -Os -ffunction-sections -fdata-sections \
        -fno-common -mcpu=cortex-m4 -mthumb -mabi=aapcs \
        -I /tmp/gateway-protocol/include \
        -c /tmp/gateway-protocol/ghost_protocol.c \
        -o /tmp/gateway-protocol/ghost_protocol.o

FROM toolchain AS participant-runtime

ARG VCS_REF=unknown
# 1 packet, 2 journal, 3 both (firmware_levels/README.md).
ARG GHOSTTAG_LEVEL=3
ENV GHOSTTAG_LEVEL=${GHOSTTAG_LEVEL}

ENV PYTHONPATH=/opt/labkit

# labkit (results.json + report.html) comes from the shared base image.
COPY --from=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.16.0 /opt/labkit /opt/labkit

LABEL org.opencontainers.image.title="GhostTag Apocalypse participant runtime" \
      org.opencontainers.image.revision="${VCS_REF}"

# Challenge Jobs intentionally have no Internet access. Cache the SVD in a
# small runtime layer so Renode never waits on one download per emulated board.
RUN mkdir -p /opt/renode/svd \
    && wget -q \
      "https://dl.antmicro.com/projects/renode/svd/NRF52840.svd.gz" \
      -O /opt/renode/svd/NRF52840.svd.gz \
    && sed -i \
      's|@https://dl.antmicro.com/projects/renode/svd/NRF52840.svd.gz|@/opt/renode/svd/NRF52840.svd.gz|' \
      /opt/renode/platforms/cpus/nrf52840.repl

RUN mkdir -p /workspace/build /workspace/output /workspace/firmware \
    /workspace/firmware_seed /workspace/problem_seed /workspace/support \
    /workspace/renode /workspace/harness

WORKDIR /workspace

COPY --chmod=0755 docker/scripts/ /workspace/scripts/
COPY harness/ /workspace/harness/
COPY firmware/ /workspace/firmware_seed/
COPY firmware_levels/ /tmp/firmware_levels/
RUN case "${GHOSTTAG_LEVEL}" in \
        1|2) cp "/tmp/firmware_levels/level${GHOSTTAG_LEVEL}.c" \
                /workspace/firmware_seed/ghost_protocol.c ;; \
        3) ;; \
        *) echo "GHOSTTAG_LEVEL must be 1, 2 or 3" >&2; exit 1 ;; \
    esac \
    && rm -rf /tmp/firmware_levels
COPY ide/problem/ /workspace/problem_seed/
RUN python3 /workspace/scripts/render_problem.py "${GHOSTTAG_LEVEL}" \
        /workspace/problem_seed/problem.md /workspace/problem_seed/problem.md
COPY --chmod=0444 ide/renode/README.md /workspace/renode/README.md
COPY --chmod=0555 docker/scripts/generate_swarm_resc.py /workspace/renode/generate_swarm_resc.py
COPY --chmod=0555 docker/scripts/run_test.sh /workspace/renode/run_test.sh
RUN cp /opt/renode/platforms/cpus/nrf52840.repl /workspace/renode/nrf52840.repl \
    && chmod 0444 /workspace/renode/nrf52840.repl
COPY support/ /workspace/support/
COPY --chmod=0444 firmware/tests/test_protocol.c /workspace/support/check/test_protocol.c
COPY --from=gateway-protocol-builder /tmp/gateway-protocol/ghost_protocol.o \
    /workspace/support/gateway/ghost_protocol.o
# The gateway's firmware holds no participant code, and it is the same for every run of the default
# sector and fleet (6 tags, sector 0): built here once, with the build directory a run uses, and kept
# in the trusted tree that the participant's user cannot read.  A run of another sector or fleet
# size builds its own (build_firmware.sh).
RUN west build -p always -b nrf52840dk/nrf52840 -d /workspace/build/gateway \
        /workspace/support/gateway -- \
        -DGHOST_TAG_COUNT=6 -DGHOST_TAG_ID_BASE=0 -DGHOST_SECTOR=0 \
    && install -D -m 0644 /workspace/build/gateway/zephyr/zephyr.elf \
        /workspace/support/gateway-prebuilt/zephyr.elf \
    && rm -rf /workspace/build/gateway

# The trusted trees are root-owned. The participant's file is compiled and run as the uid
# of the participant's side (docker/scripts/participant_build.py), which must not read the
# suite, the compiled reference next to the gateway, the provisioning keys or the validator:
# labkit.sandbox checks that before any participant code runs.
RUN ln -s /workspace/scripts/check.sh /usr/local/bin/check
RUN chown -R root:root /workspace \
    && find /workspace -type f -exec chmod u+rw,go+r {} + \
    && find /workspace -type d -exec chmod u+rwx,go+rx {} + \
    && chmod -R go-w /workspace \
    && chmod 0755 \
        /workspace/harness /workspace/harness/lab_results.py \
        /workspace/scripts/build_firmware.sh /workspace/scripts/check.sh \
        /workspace/scripts/entrypoint.sh /workspace/scripts/generate_report.py \
        /workspace/scripts/generate_swarm_resc.py /workspace/scripts/run_test.sh \
        /workspace/scripts/start_ide.sh /workspace/scripts/validate_swarm.py \
    && chmod -R go-rwx /workspace/support /workspace/harness /workspace/scripts \
        /workspace/build

ENTRYPOINT ["/bin/bash", "/workspace/scripts/entrypoint.sh"]
