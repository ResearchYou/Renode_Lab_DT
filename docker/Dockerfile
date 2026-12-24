FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Scenario level (1 = course lab, B1 only; 2 = hackathon, B1-B3). It is the default of the
# starter build and of the bus-controller plan (trusted/bc/Kconfig, firmware/Kconfig); the
# entrypoint passes it on both west command lines as well.
ARG HALO_LEVEL=2
ENV HALO_LEVEL=${HALO_LEVEL}

# Platform layout (contract section 3): seeds, the trusted harness outside the participant
# paths, scripts, output. Only /workspace/output and /tmp are writable for uid 65534.
RUN mkdir -p /workspace/firmware /workspace/output /workspace/renode \
    /workspace/firmware_seed /workspace/problem_seed /workspace/scripts /workspace/harness \
    && chmod 0755 /workspace/harness /workspace/scripts

WORKDIR /workspace

# The harness is trusted/ minus reference/: the reference solution never enters the image.
COPY trusted/bc/ /workspace/harness/bc/
COPY trusted/common/ /workspace/harness/common/
COPY trusted/fakefc/ /workspace/harness/fakefc/
COPY trusted/tools/ /workspace/harness/tools/
COPY trusted/run_bc.sh /workspace/harness/run_bc.sh
COPY trusted/harness/ /workspace/harness/harness/
COPY docker/scripts/ /workspace/scripts/
COPY firmware/ /workspace/firmware_seed/
COPY firmware/ /workspace/firmware/
COPY ide/problem/ /workspace/problem_seed/
COPY renode/ /workspace/renode/

# The image's level is written into both seeded prj.conf files (the repository's stays as it
# is) and stated in problem_seed/LEVEL.md so the participant can see which level this image
# runs; the trusted harness still overrides the build with the image's level.
RUN sed -i "s/^CONFIG_HALO_LEVEL=.*/CONFIG_HALO_LEVEL=${HALO_LEVEL}/" \
        /workspace/firmware/prj.conf /workspace/firmware_seed/prj.conf \
    && case "${HALO_LEVEL}" in \
         1) rm -f /workspace/problem_seed/incidents/b2-dump.txt /workspace/problem_seed/incidents/b3-uplink.txt \
            && printf '%s\n' 'This session runs level 1: The science pass, the three CAL windows (3.0, 3.5, 4.0 s), the second science pass and a 220-command NOP burst from 6.5 s (40 groups of 5, 6 command frames every 1.35 ms) arrive on the fixed plan. There is no DUMP_LOG; dump-log passes as "not in plan (level 1)". All 11 checks must pass.' > /workspace/problem_seed/LEVEL.md ;; \
         2) printf '%s\n' 'This session runs level 2: Everything in level 1, plus a CAL at 8.5 s, the same 220-command NOP burst from 6.5 s (40 groups of 5, 6 command frames every 1.35 ms), six TRACE requests ids 221-226 at 7.4995 s one per 1.4 ms, a PARAM_SET id 227 at 7.8 s, and DUMP_LOG requests at 7.0 and 8.6 s. Each DUMP_LOG must return every part within 1.0 s while HK continues to be answered, and no three HK frames in a row may go missing. All 11 checks must pass.' > /workspace/problem_seed/LEVEL.md ;; \
         *) echo "HALO_LEVEL must be 1 or 2" >&2; exit 1 ;; \
       esac

# setpriv (util-linux) runs participant code as uid 65534; pkill/pgrep (procps) clean up.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps \
    && rm -rf /var/lib/apt/lists/* \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/run_bc.sh /workspace/harness/tools/*.sh \
       /workspace/harness/tools/*.py /workspace/harness/harness/*.sh /workspace/harness/harness/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/output \
       /workspace/firmware_seed /workspace/problem_seed /workspace/renode \
    && chmod -R go-w /workspace/harness /workspace/scripts /workspace/firmware_seed \
       /workspace/problem_seed /workspace/renode \
    && chown -R 65534:65534 /workspace/firmware \
    && mkdir -p /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase \
    && chmod 0777 /opt/zephyrproject/zephyr/.cache /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase

ENTRYPOINT ["/bin/bash"]