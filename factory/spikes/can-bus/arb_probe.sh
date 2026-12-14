#!/usr/bin/env bash
# Review probe: does the lower CAN id win, or the machine order? E2 as is, then E2 with the
# role words of n0 and n1 swapped (n0 sends 0x100, n1 sends 0x200).
# Run: ./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/can-bus \
#   --firmware-path /work/cb --cpu 4 --mem 6Gi --timeout 900 --cmd 'bash /work/cb/arb_probe.sh'
set -uo pipefail
cp -r /work/cb /tmp/c && cd /tmp/c
R=/tmp/c/results
RUN_ONLY=e2 bash run_spike.sh $R -n; echo "e2 rc=$?"
mkdir -p $R/e2s/run0
sed -e 's/0x080fc000 0x30200$/0x080fc000 0xAAAAA/' -e 's/0x080fc000 0x30201$/0x080fc000 0x30200/' \
    -e 's/0x080fc000 0xAAAAA$/0x080fc000 0x30201/' -e "s#$R/e2/run0#$R/e2s/run0#g" \
    $R/e2/run0/run.resc > $R/e2s/run0/run.resc
grep -n -E "mach create|0x080fc000" $R/e2s/run0/run.resc
timeout 300 renode --disable-xwt --console -e "include @$R/e2s/run0/run.resc" < /dev/null > $R/e2s/run0/renode.out 2>&1
echo "e2s rc=$? errors=$(grep -c 'error executing' $R/e2s/run0/renode.out)"
python3 - "$R" <<'PY'
import re, sys, collections
R = sys.argv[1]
for name in ("e2", "e2s"):
    d = f"{R}/{name}/run0"
    first = collections.Counter(); pairs = 0; singles = 0; gaps = []
    groups = collections.OrderedDict()
    for line in open(f"{d}/uart-n2.log", errors="replace"):
        m = re.search(r"t=(\d+) RX id=([0-9a-f]+) data=([0-9a-f]+)", line)
        if m:
            groups.setdefault(m.group(3), []).append((int(m.group(1)), m.group(2)))
    for stamp, rx in groups.items():
        if len(rx) == 2:
            pairs += 1; first[rx[0][1]] += 1; gaps.append(rx[1][0] - rx[0][0])
        else:
            singles += 1
    tx = {}
    for n in ("n0", "n1"):
        ids = set()
        for line in open(f"{d}/uart-{n}.log", errors="replace"):
            if " TX " in line: ids.add("tx")
        tx[n] = sum(1 for l in open(f"{d}/uart-{n}.log", errors="replace") if " TX " in l)
    roles = re.findall(r"0x080fc000 (0x[0-9a-f]+)", open(f"{d}/run.resc").read())
    boot = {n: next((l.strip() for l in open(f"{d}/uart-{n}.log", errors="replace") if "BOOT" in l), "") for n in ("n0", "n1", "n2")}
    print(f"{name}: roles={roles} boot={boot} tx={tx} rx_groups={len(groups)} pairs={pairs} singles={singles} "
          f"first={dict(first)} gap_us_min={min(gaps) if gaps else None} max={max(gaps) if gaps else None}")
PY
