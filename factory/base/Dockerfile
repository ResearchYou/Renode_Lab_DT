# Shared runtime for every Renode lab scenario. Scenario images start FROM this,
# so the multi-GB toolchain layers are pulled once per worker and shared.
#
# Build on the cluster:  factory/bin/lab build factory --dockerfile base/Dockerfile \
#                            --image renode-lab/base:zephyr4.4.1-renode1.16.1
FROM docker.io/library/ubuntu:24.04

ARG RENODE_VERSION=1.16.1
ARG ZEPHYR_VERSION=v4.4.1

ENV DEBIAN_FRONTEND=noninteractive \
    ZEPHYR_BASE=/opt/zephyrproject/zephyr \
    ZEPHYR_TOOLCHAIN_VARIANT=zephyr \
    ZEPHYR_SDK_INSTALL_DIR=/opt/zephyr-sdk \
    PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}" \
    MONO_GC_PARAMS=soft-heap-limit=2g \
    PYTHONDONTWRITEBYTECODE=1

# Zephyr 24.04 host requirements, a native compiler for host-side unit tests,
# and a bare-metal Arm toolchain for scenarios that do not use Zephyr.
RUN apt-get update && apt-get install -y --no-install-recommends \
      bash bc ca-certificates ccache cmake curl device-tree-compiler file gcc g++ \
      gcc-multilib g++-multilib git gperf libmagic1 make ninja-build python3 python3-dev \
      python3-pip python3-setuptools python3-venv python3-wheel wget xz-utils \
      gcc-arm-none-eabi libnewlib-arm-none-eabi libstdc++-arm-none-eabi-newlib binutils-arm-none-eabi \
      time jq \
    && rm -rf /var/lib/apt/lists/*

RUN wget -q "https://github.com/renode/renode/releases/download/v${RENODE_VERSION}/renode-${RENODE_VERSION}.linux-portable.tar.gz" \
      -O /tmp/renode.tar.gz \
    && mkdir -p /opt/renode \
    && tar xzf /tmp/renode.tar.gz -C /opt/renode --strip-components=1 \
    && rm /tmp/renode.tar.gz \
    && renode --version

# Runs are offline on the cluster: cache every SVD the bundled platforms reference
# and point the .repl files at the local copies.
RUN mkdir -p /opt/renode/svd && cd /opt/renode/platforms \
    && grep -rhoE '@https://dl\.antmicro\.com/projects/renode/svd/[^ "]+' . | sort -u | sed 's/^@//' > /tmp/svd-urls \
    && while read -r url; do \
         f="/opt/renode/svd/$(basename "$url")"; \
         wget -q "$url" -O "$f" || { rm -f "$f"; echo "skip $url"; continue; }; \
         grep -rlF "@$url" . | xargs -r sed -i "s|@$url|@$f|g"; \
       done < /tmp/svd-urls \
    && echo "cached $(ls /opt/renode/svd | wc -l) SVD files"

# Pinned Zephyr with only the modules lab scenarios use (Nordic, STM32, CMSIS, mbedTLS).
RUN python3 -m venv /opt/zephyr-venv \
    && pip install --no-cache-dir west \
    && mkdir -p /opt/zephyrproject \
    && git clone --depth 1 --branch "${ZEPHYR_VERSION}" https://github.com/zephyrproject-rtos/zephyr /opt/zephyrproject/zephyr \
    && west init -l /opt/zephyrproject/zephyr \
    && cd /opt/zephyrproject \
    && west update --narrow cmsis cmsis_6 hal_nordic hal_stm32 mbedtls \
    && west zephyr-export \
    && pip install --no-cache-dir -r /opt/zephyrproject/zephyr/scripts/requirements-base.txt \
    && pip install --no-cache-dir pytest pyyaml \
    && cd /opt/zephyrproject/zephyr \
    && west sdk install --install-dir /opt/zephyr-sdk --gnu-toolchains arm-zephyr-eabi riscv64-zephyr-elf \
    && rm -rf /root/.cache

# ST's sensor HAL (hal_st): Zephyr's ST MEMS drivers (LIS2DW12, LSM6DSO, ...) depend on it and
# are silently set to n without it. Kept as its own layer so adding it did not rebuild the SDK.
RUN cd /opt/zephyrproject && west update --narrow hal_st

# Zephyr 4.4.1's mbedtls module builds its crypto from the separate tf-psa-crypto module, so
# CONFIG_MBEDTLS fails at configure time without it ("TF-PSA-Crypto target ... does not
# exist"). cryptography signs test images on the host side; construct runs Renode's own
# tools/csv2resd. Own layer, so the SDK layer above is reused.
RUN cd /opt/zephyrproject && west update --narrow tf-psa-crypto \
    && /opt/zephyr-venv/bin/pip install --no-cache-dir cryptography construct

LABEL org.opencontainers.image.title="Renode lab base runtime" \
      org.opencontainers.image.description="Renode ${RENODE_VERSION} + Zephyr ${ZEPHYR_VERSION} (arm, riscv64) + bare-metal arm-none-eabi"

# labkit (results.json + report.html + Renode helpers) for every scenario validator.
# Last layer, so labkit changes do not invalidate the toolchain layers above.
COPY kit/labkit /opt/labkit/labkit
ENV PYTHONPATH=/opt/labkit
# Which labkit this image holds. Tags that end in -kitX.Y.Z are never rebuilt; the plain
# tag zephyr4.4.1-renode1.16.1 is the old moving one (labkit 1.2.0 on 24 Dec).
ARG LABKIT_VERSION=unknown
LABEL lab.labkit.version="${LABKIT_VERSION}"
ENV LABKIT_VERSION=${LABKIT_VERSION}
