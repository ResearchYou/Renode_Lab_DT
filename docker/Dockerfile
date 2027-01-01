# Level 1 is built; levels 2 and 3 are designed in docs/SCENARIO.md and not built yet.
ARG SP_LEVEL=1

# The base image brings labkit 1.10.0 in /opt/labkit (sandbox, completion, prebuilt, Resc.power_cut, busy marks, late loops).
FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0

ARG SP_LEVEL
ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"
ENV PYTHONPATH=/opt/labkit
ENV SP_STATION=/opt/skypatch/station
LABEL skypatch.level=${SP_LEVEL}
RUN test "${SP_LEVEL}" = 1 && python3 -c "import cryptography, labkit.sandbox, labkit.completion, labkit.prebuilt"

WORKDIR /workspace
RUN mkdir -p scripts problem_seed output harness
COPY trusted/common/ harness/common/
COPY trusted/gateway/ harness/gateway/
COPY trusted/raider/ harness/raider/
COPY trusted/station/ harness/station/
COPY trusted/harness/ harness/harness/
COPY trusted/tools/build_images.sh trusted/tools/sign_image.py trusted/tools/gen_pubkey.py trusted/tools/gen_resc.py trusted/tools/sp_witness.py harness/tools/
COPY docker/scripts/entrypoint.sh scripts/
COPY firmware/ firmware/
COPY ide/problem/problem.md docs/hints.md problem_seed/

# Bootloader, gateway, attacker and the station template are built here once; the signing keys are drawn here.
RUN bash harness/tools/build_images.sh /workspace/harness \
    && cp -r firmware firmware_seed \
    && rm -rf harness/station/bootloader \
    && chown -R root:root /workspace \
    && chmod -R go-w /workspace \
    && chmod -R go-rwx harness

ENTRYPOINT ["/bin/bash"]
