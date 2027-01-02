FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.16.0

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Scenario level (1 = course lab, B1 only; 2 = hackathon, B1-B3). It is the default of the
# starter build and of the bus-controller plan (trusted/bc/Kconfig, firmware/Kconfig); the
# entrypoint passes it on both west command lines as well.
ARG HALO_LEVEL=2
ENV HALO_LEVEL=${HALO_LEVEL}

# Platform layout (contract section 3): seeds, the trusted harness outside the participant
# paths, scripts, output. The harness is root-only (0700); scripts stay readable and not writable.
RUN mkdir -p /workspace/firmware /workspace/output /workspace/renode \
    /workspace/firmware_seed /workspace/problem_seed /workspace/scripts /workspace/harness \
    && chmod 0700 /workspace/harness && chmod 0755 /workspace/scripts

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
            && printf '%s\n' 'This session runs level 1: The science pass, the three CAL windows (3.0, 3.5, 4.0 s), a command script of 160 NOP commands from 6.5 s (10 blocks of 16, one block every 9.0 ms) and the second science pass arrive on the plan. There is no DUMP_LOG; dump-log passes as "not in plan (level 1)". All 12 checks must pass.' > /workspace/problem_seed/LEVEL.md ;; \
         2) printf '%s\n' 'This session runs level 2: Everything in level 1, plus a CAL at 8.5 s, DUMP_LOG requests at 7.0 and 8.6 s, six TRACE requests from 7.4995 s, and three single commands from 7.80 s: PARAM_SET index 63, PARAM_SET index 64 (status 2) and op 5 (status 1). Each DUMP_LOG must return every part within 1.0 s while HK continues to be answered, and no three HK frames in a row may go missing. All 12 checks must pass.' > /workspace/problem_seed/LEVEL.md ;; \
         *) echo "HALO_LEVEL must be 1 or 2" >&2; exit 1 ;; \
       esac

# labkit.sandbox builds the participant's firmware as its own user and kills what it started;
# util-linux and procps remain in the image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps \
    && rm -rf /var/lib/apt/lists/* \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/run_bc.sh /workspace/harness/tools/*.sh \
       /workspace/harness/tools/*.py /workspace/harness/harness/*.sh /workspace/harness/harness/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/output \
       /workspace/firmware_seed /workspace/problem_seed /workspace/renode \
    && chmod -R go-rwx /workspace/harness \
    && chmod -R go-w /workspace/scripts /workspace/firmware_seed \
       /workspace/problem_seed /workspace/renode \
    && chown -R 65534:65534 /workspace/firmware \
    && mkdir -p /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase \
    && chmod 0777 /opt/zephyrproject/zephyr/.cache /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase

# The trusted bus controller is the same in every run but for its phase, a word in flash that
# set_phase.py writes: built here once per level, and run_eval.sh takes it only if sources, toolchain
# and options are still the recorded ones. Both levels, because HALO_LEVEL can be overridden.
RUN for level in 1 2; do \
      west build -p always -b stm32f4_disco -d /tmp/bc /workspace/harness/bc -- \
          -DCONFIG_HALO_LEVEL=$level -DHALO_SCI_N=512 -DUSER_CACHE_DIR=/tmp/zcache \
      && PYTHONPATH=/opt/labkit python3 -P -m labkit.prebuilt save /workspace/harness/prebuilt bc-l$level \
          --elf /tmp/bc/zephyr/zephyr.elf --source /workspace/harness/bc --source /workspace/harness/common \
          --define BOARD=stm32f4_disco --define CONFIG_HALO_LEVEL=$level --define HALO_SCI_N=512 \
      || exit 1; \
    done; rm -rf /tmp/bc /tmp/zcache

ENTRYPOINT ["/bin/bash"]