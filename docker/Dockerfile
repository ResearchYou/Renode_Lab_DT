# 1: routing and single-frame UDS. 2: multi-frame reads. 3: sessions and security access.
ARG VG_LEVEL=1

# The base image brings labkit 1.5.0 in /opt/labkit (sandbox, hostjudge, completion), gcc and util-linux.
FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.5.0 AS common

ENV PATH="/opt/zephyr-venv/bin:/opt/renode:${PATH}"

RUN PYTHONPATH=/opt/labkit python3 -c "import labkit.sandbox, labkit.hostjudge, labkit.completion" && command -v gcc unshare

WORKDIR /workspace
RUN mkdir -p scripts problem_seed output harness/include

COPY trusted/common/ harness/common/
COPY trusted/node/ harness/node/
COPY trusted/renode/LabSTMCAN.cs harness/renode/LabSTMCAN.cs
COPY trusted/harness/grade.py trusted/harness/lab_results.py harness/harness/
COPY trusted/tools/check_gw.py trusted/tools/gen_resc.py harness/tools/
COPY trusted/native/driver.c trusted/native/suite.py harness/native/
COPY docker/scripts/entrypoint.sh scripts/
COPY ide/problem/ /tmp/problem/
COPY docker/scripts/render_statement.py /tmp/render_statement.py
COPY docs/hints.md docs/vangate.dbc problem_seed/

# The key constant of security access is drawn per image and is not in git. The trusted node is
# built with it; grade.py copies it into the participant's build. The node is built here once.
RUN python3 -c "import secrets; print('#ifndef GW_KEY_CONST\n#define GW_KEY_CONST 0x%08Xu\n#endif' % secrets.randbits(32))" \
        > harness/include/gw_seedkey_const.h \
    && cp harness/include/gw_seedkey_const.h harness/common/ \
    && (west build -p always -b stm32f4_disco -d /tmp/node harness/node -- -DUSER_CACHE_DIR=/tmp/zcache \
        > /tmp/node.log 2>&1 || (tail -60 /tmp/node.log; exit 1)) \
    && cp /tmp/node/zephyr/zephyr.elf harness/node.elf \
    && rm -rf /tmp/node /tmp/zcache /tmp/node.log

# The starter of a level is the reference of the level before it; no later level is in the image.
FROM common AS level-1
COPY firmware/ /workspace/firmware/
COPY firmware/ /workspace/firmware_seed/

FROM common AS level-2
COPY firmware-l2/ /workspace/firmware/
COPY firmware-l2/ /workspace/firmware_seed/

FROM common AS level-3
COPY firmware-l3/ /workspace/firmware/
COPY firmware-l3/ /workspace/firmware_seed/

FROM level-${VG_LEVEL}
ARG VG_LEVEL
ENV VG_LEVEL=${VG_LEVEL}
LABEL vangate.level=${VG_LEVEL}

# The statement is rendered by docker/scripts/render_statement.py (the test uses the same
# script). Everything of the grader's is root's alone: participant code runs as another user
# (harness/harness/grade.py).
RUN python3 /tmp/render_statement.py "${VG_LEVEL}" /tmp/problem /workspace/problem_seed/problem.md \
    && rm -f /tmp/render_statement.py \
    && cd /workspace && rm -rf /tmp/problem \
    && chmod +x scripts/entrypoint.sh \
    && chown -R root:root /workspace \
    && chmod -R go-w /workspace \
    && chmod -R go-rwx harness

ENTRYPOINT ["/bin/bash"]
