# ── Stage 1: Build Vue report template ──
FROM node:20-alpine AS report-build
WORKDIR /app
COPY report-app/package.json report-app/package-lock.json ./
RUN npm ci
COPY report-app/ .
RUN npm run build

# ── Stage 2: Digital twin runtime ──
FROM ubuntu:24.04

ARG RENODE_VERSION=1.15.3

ENV DEBIAN_FRONTEND=noninteractive
ENV PATH="/opt/renode:${PATH}"
ENV PYTHONPATH=/opt/labkit

# labkit (results.json + report.html + Renode helpers) comes from the shared base image.
COPY --from=10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1 /opt/labkit /opt/labkit

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc-arm-none-eabi \
    libnewlib-arm-none-eabi \
    libstdc++-arm-none-eabi-newlib \
    cmake \
    build-essential \
    git \
    python3 \
    python3-matplotlib \
    wget \
    ca-certificates \
    util-linux \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Install Renode portable (includes its own Mono runtime)
RUN wget -q https://github.com/renode/renode/releases/download/v${RENODE_VERSION}/renode-${RENODE_VERSION}.linux-portable.tar.gz \
    && mkdir -p /opt/renode \
    && tar xzf renode-${RENODE_VERSION}.linux-portable.tar.gz -C /opt/renode --strip-components=1 \
    && rm renode-${RENODE_VERSION}.linux-portable.tar.gz

# Renode's STM32F4 platform applies an SVD from dl.antmicro.com at every start. Cluster pods
# have no DNS, so each run spent about 100 s in five download retries. Fetch it once here
# and point the platform files at the local copy.
RUN mkdir -p /opt/renode/svd \
    && wget -q -O /opt/renode/svd/STM32F40x.svd.gz https://dl.antmicro.com/projects/renode/svd/STM32F40x.svd.gz \
    && grep -rl 'dl.antmicro.com/projects/renode/svd/STM32F40x.svd.gz' /opt/renode/platforms \
       | xargs -r sed -i 's#@https://dl.antmicro.com/projects/renode/svd/STM32F40x.svd.gz#@/opt/renode/svd/STM32F40x.svd.gz#' \
    && ! grep -rq 'dl.antmicro.com/projects/renode/svd/STM32F40x' /opt/renode/platforms

# The validator needs labkit 1.2.0 (void runs): stop the build on an older base image.
RUN python3 -c "from labkit import Results; Results.infrastructure_error; Results.baseline"

# Create working directories
RUN mkdir -p /workspace/firmware /workspace/build /workspace/output /workspace/renode \
    /workspace/harness

WORKDIR /workspace

COPY docker/scripts/ /workspace/scripts/
COPY harness/ /workspace/harness/
COPY renode/ /workspace/renode/
COPY firmware/ /workspace/firmware/
# Pristine copies: the persona harness and the IDE seed participant workspaces from these.
COPY firmware/ /workspace/firmware_seed/
COPY ide/problem/ /workspace/problem_seed/
COPY --from=report-build /app/dist/index.html /workspace/scripts/report_template.html
# Participant builds run as uid 65534 (docker/scripts/build_firmware.sh): the trusted trees
# and the ELF drop point are root-owned and not group/other writable; only /workspace/firmware
# stays writable for the IDE and the participant's own builds.
RUN chmod +x /workspace/scripts/*.sh /workspace/harness/*.py \
    && chown -R root:root /workspace/scripts /workspace/harness /workspace/renode \
        /workspace/output /workspace/build /workspace/firmware_seed /workspace/problem_seed \
    && chmod -R go-w /workspace/scripts /workspace/harness /workspace/renode \
        /workspace/firmware_seed /workspace/problem_seed \
    && chmod 0755 /workspace/output /workspace/build /workspace/harness \
    && chmod 0777 /workspace/firmware

ENTRYPOINT ["/bin/bash"]
