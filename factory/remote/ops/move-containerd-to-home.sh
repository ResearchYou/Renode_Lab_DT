#!/bin/bash
# Move /var/lib/containerd from the root volume to /home and mount it back at the same path.
#
#   bash lab-switch.sh check     read-only: what would be stopped, how much is left to copy
#   bash lab-switch.sh switch    stop the containers of this node, copy the rest, switch, start again
#   bash lab-switch.sh cleanup   delete the old copy on the root volume (only after `switch` was verified)
#
# Nothing is deleted before `cleanup`. The old tree stays at $OLD until then.
# Undo before cleanup: stop kubelet and containerd, umount /var/lib/containerd, rmdir it,
#   mv $OLD /var/lib/containerd, restore /etc/fstab from $BK/fstab,
#   rm -r /etc/systemd/system/containerd.service.d/10-storage-on-home.conf, daemon-reload, start both.
set -eEu
STOPPED=no; SWITCHED=no
on_error() {
  echo "$(date +%T) STOP: failed at line $1"
  if [ $STOPPED = yes ] && [ $SWITCHED = no ]; then
    echo "$(date +%T) nothing switched; starting the services again on the old tree"
    systemctl start containerd || true; [ $MASTER = yes ] && systemctl start docker.service || true; systemctl start kubelet || true
  fi
}
trap 'on_error $LINENO' ERR
SRC=/var/lib/containerd
DST=/home/k8s-data/containerd
OLD=/var/lib/containerd.pre-move-20261225
BK=/home/k8s-data/backup-20261225
LOG=/home/k8s-data/switch.log
FSTAB_LINE="$DST $SRC none bind,nofail,x-systemd.requires-mounts-for=/home 0 0"
RSYNC=(rsync -aHAX --numeric-ids --sparse --delete)
MASTER=no; [ -e /etc/kubernetes/manifests/etcd.yaml ] && MASTER=yes

step() { echo "$(date +%T) $*"; }
names() {  # namespace/pod/container of every running container
  for id in $(crictl ps -q 2>/dev/null); do
    crictl inspect -o go-template --template \
      '{{index .status.labels "io.kubernetes.pod.namespace"}}/{{index .status.labels "io.kubernetes.pod.name"}}/{{.status.metadata.name}}' "$id" 2>/dev/null
    echo
  done | grep . | sort
}

preflight() {
  findmnt -n /home >/dev/null || { echo "STOP: /home is not a mount"; exit 1; }
  if mountpoint -q $SRC; then echo "STOP: $SRC is already a mount point"; exit 1; fi
  [ -d $DST ] || { echo "STOP: no first copy at $DST"; exit 1; }
  [ ! -e $OLD ] || { echo "STOP: $OLD exists"; exit 1; }
  pgrep -f "rsync .*$DST" >/dev/null && { echo "STOP: a copy pass is still running"; exit 1; }
  local need free
  need=$(du -sx --block-size=1M $SRC | cut -f1); free=$(df --output=avail --block-size=1M /home | tail -1)
  have=$(du -sx --block-size=1M $DST | cut -f1)
  echo "source ${need} MiB, copied ${have} MiB, free on /home ${free} MiB"
  [ $((free + have)) -gt $((need + 20000)) ] || { echo "STOP: not enough room on /home"; exit 1; }
}

case "${1:-}" in
check)
  echo "host $(hostname) master=$MASTER"
  preflight
  echo "-- containers that a switch stops:"; names
  echo "-- lab runs here: $(names | grep -c '^lab-factory/' || true)"
  tail -3 /home/k8s-data/precopy.log 2>/dev/null
  ;;

switch)
  mkdir -p $BK
  exec > >(tee -a $LOG) 2>&1
  step "switch on $(hostname) master=$MASTER"
  preflight
  if [ "${2:-}" != "--with-lab-runs" ] && names | grep -q '^lab-factory/'; then
    echo "STOP: lab runs still on this node"; names | grep '^lab-factory/'; exit 1
  fi

  step "backups: fstab, kubelet config, list of containers, writable layers"
  cp -a /etc/fstab $BK/fstab
  cp -a /var/lib/kubelet/config.yaml $BK/kubelet-config.yaml
  names > $BK/containers-before.txt || true
  mkdir -p $BK/upper
  findmnt -rn -t overlay -o TARGET,OPTIONS | grep "k8s.io" | while read -r target opts; do
    id=$(echo "$target" | sed 's#.*/k8s.io/\([0-9a-f]*\)/rootfs#\1#')
    upper=$(echo "$opts" | tr ',' '\n' | sed -n 's/^upperdir=//p')
    name=$(crictl inspect -o go-template --template \
      '{{index .status.labels "io.kubernetes.pod.namespace"}}_{{index .status.labels "io.kubernetes.pod.name"}}_{{.status.metadata.name}}' "$id" 2>/dev/null || true)
    [ -n "$name" ] || continue
    case "$name" in lab-factory_*) continue ;; esac
    tar --xattrs --xattrs-include='*' -C "$upper" -czf "$BK/upper/$name.tar.gz" . 2>/dev/null || echo "WARN: no backup of $name"
  done || true
  ls $BK/upper | wc -l | sed 's/^/writable layers saved: /'

  step "copy pass while still running"
  rc=0; "${RSYNC[@]}" $SRC/ $DST/ || rc=$?
  if [ $rc -ne 0 ] && [ $rc -ne 24 ] && [ $rc -ne 23 ]; then echo "STOP: copy failed rc=$rc"; exit 1; fi

  T0=$(date +%s)
  STOPPED=yes
  step "stop kubelet"
  systemctl stop kubelet
  if [ $MASTER = yes ]; then
    step "stop docker (registry, buildkitd)"
    systemctl stop docker.socket docker.service
  fi
  step "stop containers"
  crictl ps -q | xargs -r -n1 -P24 crictl stop --timeout 45 >/dev/null 2>&1 || true
  step "stop pod sandboxes"
  crictl pods -q | xargs -r -n1 -P24 crictl stopp >/dev/null 2>&1 || true
  if [ $MASTER = yes ]; then
    step "copy of etcd data (stopped)"
    cp -a /var/lib/etcd $BK/etcd
  fi
  step "stop containerd"
  systemctl stop containerd
  sleep 2
  if pgrep -x containerd-shim >/dev/null; then
    step "shims still alive, ending their containers"
    for shim in $(pgrep -x containerd-shim); do pkill -TERM -P "$shim" || true; done; sleep 5
    for shim in $(pgrep -x containerd-shim); do pkill -KILL -P "$shim" || true; done; sleep 2
    pkill -TERM -x containerd-shim || true; sleep 2
  fi
  for m in $(findmnt -rn -o TARGET | grep -E '^/(run|var/lib)/containerd/' | sort -r || true); do umount "$m" 2>/dev/null || umount -l "$m" || true; done
  left=$(findmnt -rn -o TARGET | grep -cE '^/(run|var/lib)/containerd/' || true)
  if [ "$left" != 0 ]; then echo "$left mounts left under containerd"; false; fi
  if pgrep -x containerd-shim >/dev/null; then echo "container shims still alive"; false; fi

  step "final copy"
  "${RSYNC[@]}" $SRC/ $DST/
  step "compare"
  "${RSYNC[@]}" -n --itemize-changes $SRC/ $DST/ > $BK/compare.txt
  diffs=$(wc -l < $BK/compare.txt)
  if [ "$diffs" -ne 0 ]; then echo "$diffs differences after the final copy, see $BK/compare.txt"; false; fi
  echo "source and copy identical ($(find $DST -xdev | wc -l) entries, source $(find $SRC -xdev | wc -l))"

  step "switch"
  mv $SRC $OLD
  SWITCHED=yes
  mkdir $SRC
  chmod --reference=$OLD $SRC; chown --reference=$OLD $SRC; chcon --reference=$OLD $SRC
  grep -qF "$FSTAB_LINE" /etc/fstab || echo "$FSTAB_LINE" >> /etc/fstab
  mkdir -p /etc/systemd/system/containerd.service.d
  cat > /etc/systemd/system/containerd.service.d/10-storage-on-home.conf <<'UNIT'
# containerd keeps its data on the /home volume (bind mount in /etc/fstab).
# It must never start on the empty directory of the root volume.
[Unit]
RequiresMountsFor=/var/lib/containerd
AssertPathIsMountPoint=/var/lib/containerd
UNIT
  restorecon -R /etc/systemd/system/containerd.service.d 2>/dev/null || true
  systemctl daemon-reload
  mount $SRC
  mountpoint -q $SRC
  [ -e $SRC/io.containerd.metadata.v1.bolt/meta.db ]

  step "start containerd"
  systemctl start containerd
  if [ $MASTER = yes ]; then step "start docker"; systemctl start docker.service; fi
  # image cleanup well before the eviction point (see lab-kubelet-gc.sh)
  if ! grep -q "^imageGC" /var/lib/kubelet/config.yaml; then
    [ -z "$(tail -c1 /var/lib/kubelet/config.yaml)" ] || echo >> /var/lib/kubelet/config.yaml
    printf 'imageGCHighThresholdPercent: 70\nimageGCLowThresholdPercent: 55\n' >> /var/lib/kubelet/config.yaml
  fi
  step "start kubelet"
  systemctl start kubelet
  step "services up after $(( $(date +%s) - T0 )) s"
  semanage fcontext -a -e /var/lib/containerd $DST 2>&1 || echo "WARN: no SELinux equivalence rule"
  sleep 20
  echo "containerd $(systemctl is-active containerd || true) kubelet $(systemctl is-active kubelet || true)"
  findmnt -no SOURCE,TARGET $SRC; df -h / /home | tail -2
  names > $BK/containers-after.txt || true
  echo "containers before $(wc -l < $BK/containers-before.txt), after so far $(wc -l < $BK/containers-after.txt)"
  step "switch done; old tree kept at $OLD"
  ;;

cleanup)
  exec > >(tee -a $LOG) 2>&1
  mountpoint -q $SRC || { echo "STOP: $SRC is not mounted from /home"; exit 1; }
  [ "$(findmnt -no SOURCE $SRC)" = "/dev/mapper/rl-home[/k8s-data/containerd]" ] || { echo "STOP: unexpected source $(findmnt -no SOURCE $SRC)"; exit 1; }
  [ -d $OLD ] || { echo "nothing to clean"; exit 0; }
  systemctl is-active -q containerd && systemctl is-active -q kubelet || { echo "STOP: services not active"; exit 1; }
  step "delete old tree $OLD"
  rm -rf --one-file-system /var/lib/containerd.pre-move-20261225
  df -h / /home | tail -2
  ;;

*) echo "usage: $0 check|switch [--with-lab-runs]|cleanup"; exit 2 ;;
esac
