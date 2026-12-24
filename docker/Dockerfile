FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

# Scenario level (1 = course lab requirements 1-4 + single-frame UDS; 2 = hackathon, all).
ARG VG_LEVEL=2
ENV VG_LEVEL=${VG_LEVEL}

RUN mkdir -p /workspace/firmware /workspace/firmware_seed /workspace/problem_seed \
    /workspace/renode /workspace/scripts /workspace/harness /workspace/output

WORKDIR /workspace

COPY trusted/common/ /workspace/harness/common/
COPY trusted/node/ /workspace/harness/node/
COPY trusted/tools/ /workspace/harness/tools/
COPY trusted/native/ /workspace/harness/native/
COPY trusted/renode/LabSTMCAN.cs /workspace/harness/renode/LabSTMCAN.cs
COPY trusted/harness/ /workspace/harness/harness/
COPY docker/scripts/ /workspace/scripts/
COPY firmware/ /workspace/firmware_seed/
COPY firmware/ /workspace/firmware/
COPY firmware-l1/ /workspace/firmware-l1-seed/
COPY ide/problem/ /workspace/problem_seed/
COPY docs/hints.md /workspace/problem_seed/hints.md
COPY docs/vangate.dbc /workspace/problem_seed/vangate.dbc
COPY renode/ /workspace/renode/

# Per-image seed/key constant: generated here, read by the trusted node build and copied
# into the participant build copy at run time. It is not in git.
RUN mkdir -p /workspace/harness/include \
    && python3 - <<'PY'
import secrets
c = secrets.randbits(32)
with open('/workspace/harness/include/gw_seedkey_const.h', 'w') as f:
    f.write('#ifndef GW_KEY_CONST\n#define GW_KEY_CONST 0x%08Xu\n#endif\n' % c)
PY
RUN cp /workspace/harness/include/gw_seedkey_const.h /workspace/harness/common/gw_seedkey_const.h

# Trusted node ELF (n0, n1, n3, n4): built once at image build, never rebuilt in a run.
RUN west build -p always -b stm32f4_disco -d /tmp/vg-node /workspace/harness/node -- \
        -DUSER_CACHE_DIR=/tmp/vg-zcache > /tmp/vg-node.log 2>&1 \
    && cp /tmp/vg-node/zephyr/zephyr.elf /workspace/harness/node.elf \
    && rm -rf /tmp/vg-node /tmp/vg-zcache /tmp/vg-node.log

# Level marker and level-specific statement in problem_seed.
RUN case "${VG_LEVEL}" in \
      1) printf '%s\n' 'This session runs level 1 (course lab): requirements 1-4 of SPEC section 4 and single-frame UDS (0x10 session control, 0x22 F195 and the unknown-DID NRC). The level-1 starter gives the mechanical parts (CAN plumbing, drop-counter tables, ISO-TP single-frame skeleton, gw_uds skeleton); you implement the decisions (validation, signal repacking, timeout rule, firewall/doors, the level-1 UDS responses). The tester sends 0x10 03, 0x22 F195 and an unknown DID; the 12 level-1 checks must pass.' > /workspace/problem_seed/LEVEL.md \
         && cp /workspace/problem_seed/problem-l1.md /workspace/problem_seed/problem.md \
         && rm -f /workspace/problem_seed/problem-l1.md \
         && rm -rf /workspace/firmware_seed /workspace/firmware \
         && cp -r /workspace/firmware-l1-seed /workspace/firmware_seed \
         && cp -r /workspace/firmware-l1-seed /workspace/firmware \
         && rm -rf /workspace/firmware-l1-seed ;; \
      2) printf '%s\n' 'This session runs level 2 (hackathon): everything in level 1 plus ISO-TP multi-frame diagnostics, security access and 0x2E. All 13 checks must pass.' > /workspace/problem_seed/LEVEL.md \
         && rm -f /workspace/problem_seed/problem-l1.md \
         && rm -rf /workspace/firmware-l1-seed ;; \
      *) echo "VG_LEVEL must be 1 or 2" >&2; exit 1 ;; \
    esac

RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux procps \
    && rm -rf /var/lib/apt/lists/* \
    && chmod +x /workspace/scripts/*.sh /workspace/harness/harness/*.sh /workspace/harness/tools/*.sh \
       /workspace/harness/tools/*.py /workspace/harness/harness/*.py \
    && chown -R root:root /workspace/harness /workspace/scripts /workspace/firmware_seed \
       /workspace/problem_seed /workspace/renode /workspace/firmware \
    && chmod -R go-w /workspace/harness /workspace/scripts /workspace/firmware_seed \
       /workspace/problem_seed /workspace/renode /workspace/firmware \
    && chown -R 65534:65534 /workspace/output \
    && mkdir -p /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase \
    && chmod 0777 /opt/zephyrproject/zephyr/.cache /opt/zephyrproject/zephyr/.cache/ToolchainCapabilityDatabase

ENTRYPOINT ["/bin/bash"]
