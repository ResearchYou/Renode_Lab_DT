FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}" \
    HOME=/tmp

# Platform layout: trusted harness outside the participant paths, scripts, output, seeds.
# Everything under /workspace is root-owned and not writable by group or others; the image
# has no reference/ tree.
RUN mkdir -p /workspace/firmware /workspace/firmware_seed /workspace/problem_seed \
    /workspace/renode /workspace/scripts /workspace/trusted /workspace/output \
    && chmod 0755 /workspace/scripts

WORKDIR /workspace

COPY trusted/ /workspace/trusted/
COPY docker/scripts/ /workspace/scripts/
COPY renode/ /workspace/renode/

# Seed firmware for now: trusted/testfw is copied to /workspace/firmware_seed (the starter
# replaces it in a later task).  /workspace/firmware stays empty until the runner unpacks
# the participant firmware there; the entrypoint falls back to firmware_seed when it is absent.
COPY trusted/testfw/ /workspace/firmware_seed/

RUN chmod +x /workspace/scripts/entrypoint.sh \
        /workspace/trusted/tools/*.sh /workspace/trusted/tools/*.py \
        /workspace/trusted/native/run_native.sh \
    && chown -R root:root /workspace \
    && chmod -R go-w /workspace

# No USER line: scenario images run as root so the platform's firmware upload can unpack
# into /workspace/firmware.
ENTRYPOINT ["/bin/bash"]
