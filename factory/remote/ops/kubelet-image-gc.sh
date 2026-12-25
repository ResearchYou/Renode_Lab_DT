#!/bin/bash
# Image cleanup starts at 70 % of the image volume and stops at 55 % (default 85/80 equals the eviction point).
# Undo: cp -a /var/lib/kubelet/config.yaml.bak-20261225 /var/lib/kubelet/config.yaml && systemctl restart kubelet
set -eu
C=/var/lib/kubelet/config.yaml
[ -e $C.bak-20261225 ] || cp -a $C $C.bak-20261225
if grep -q "^imageGC" $C; then echo "already set:"; grep "^imageGC" $C; exit 0; fi
[ -z "$(tail -c1 $C)" ] || echo >> $C
printf 'imageGCHighThresholdPercent: 70\nimageGCLowThresholdPercent: 55\n' >> $C
systemctl restart kubelet
sleep 12
echo "kubelet $(systemctl is-active kubelet)"; tail -3 $C; diff <(sed '$d' $C | sed '$d') $C.bak-20261225 && echo "rest of file unchanged"
